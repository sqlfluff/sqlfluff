# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

<!--
Note: Changes are now automatically tracked in [GitHub](https://github.com/sqlfluff/sqlfluff/releases) and will be copied in here on each release (please remember to update the issues and contributors to links!). There is no need to manually edit this file going forward.
-->
<!--Start Of Releases (DO NOT DELETE THIS LINE)-->

## [4.6.1] - 2026-12-17

## Highlights

SQLFluff 4.6.1 expands dialect coverage, fixes several cases where autofix could change
the meaning of a query or fail to finish, and improves performance for both Python and
Rust users.

* Dialect coverage. Flink 2.x gains support for model, connection and materialized
  table statements, as well as more EXPLAIN options and process table function arguments.
  PostgreSQL gains support for PostgreSQL 18’s extended NOT NULL constraints, the T-SQL
  dialect accepts QUALIFY for Microsoft Fabric, and Snowflake gains ALTER DBT PROJECT
  support and more CREATE DBT PROJECT options.
* Safer, more reliable fixes. Capitalisation rules preserve the case of non-ASCII
  letters to avoid renaming identifiers. CV11 preserves the meaning of casts followed
  by a subscript, RF03 preserves table-name quoting when qualifying references, and
  CV06 handles MySQL and MariaDB client delimiters without getting stuck. LT02 also
  stops alternating between two indentation fixes across Jinja render variants.
* Faster parsing and fixing. The experimental Rust parser builds Python tokens and
  parse trees more efficiently, cutting parse time by around 60% on the dbt models
  used in the PR benchmarks. Autofix also skips rebuilding unchanged parts of the
  parse tree on both the Python and Rust paths.
* Cleaner multiprocessing shutdown. SQLFluff cleans up worker resources when CLI
  commands finish. Python callers who reuse a Linter can release those resources
  explicitly with Linter.close() or by using it as a context manager.

This release also includes first-time contributions from **twenty-six** new contributors.
Thank you all for your contributions. 🏆

## What’s Changed

* docs: add interactive simulated demo to docs home page [#9484](https://github.com/sqlfluff/sqlfluff/pull/9484) [@peterbud](https://github.com/peterbud)
* URGENT: Fix CI mypy 2.5 [#9518](https://github.com/sqlfluff/sqlfluff/pull/9518) [@rfanth](https://github.com/rfanth)
* LT02: stop fixes flip-flopping on an untaken {% if %} after a clause [#9395](https://github.com/sqlfluff/sqlfluff/pull/9395) [@Apakottur](https://github.com/Apakottur)
* Fix ST02 IndexError on procedural CASE statements [#9498](https://github.com/sqlfluff/sqlfluff/pull/9498) [@GenoJ83](https://github.com/GenoJ83)
* Snowflake: CREATE DBT PROJECT options and ALTER DBT PROJECT [#9504](https://github.com/sqlfluff/sqlfluff/pull/9504) [@moreaupascal56](https://github.com/moreaupascal56), [@claude](https://github.com/claude)
* Snowflake: adds quoted MFA_ENROLLMENT values and MFA_POLICY in CREATE AUTHENTICATION POLICY [#9505](https://github.com/sqlfluff/sqlfluff/pull/9505) [@moreaupascal56](https://github.com/moreaupascal56), [@claude](https://github.com/claude)
* Snowflake: support CREATE OR ALTER ROW ACCESS POLICY [#9506](https://github.com/sqlfluff/sqlfluff/pull/9506) [@moreaupascal56](https://github.com/moreaupascal56), [@claude](https://github.com/claude)
* MySQL: parse LOCK INSTANCE FOR BACKUP and UNLOCK INSTANCE [#9487](https://github.com/sqlfluff/sqlfluff/pull/9487) [@gedaliakliger](https://github.com/gedaliakliger)
* CONTRIBUTING: info on response to automated review, and when stale PRs close [#9496](https://github.com/sqlfluff/sqlfluff/pull/9496) [@WittierDinosaur](https://github.com/WittierDinosaur), [@claude](https://github.com/claude), Danny Jones
* docs: explain `any` for layout spacing (#6968) [#9468](https://github.com/sqlfluff/sqlfluff/pull/9468) [@Cap-Rehan](https://github.com/Cap-Rehan)
* Capitalisation rules: change the case of ASCII letters only, so fixes don't rename non-ASCII names [#9460](https://github.com/sqlfluff/sqlfluff/pull/9460) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* generate expected yaml for jinja fixtures [#9464](https://github.com/sqlfluff/sqlfluff/pull/9464) [@Atlearia](https://github.com/Atlearia)
* Oracle: parse WITH READ ONLY subquery restriction [#9457](https://github.com/sqlfluff/sqlfluff/pull/9457) [@marinafrank](https://github.com/marinafrank), Marina Frank
* CP01: check only single tokens, so Oracle's MULTISET operators and DB2's special registers don't crash it [#9491](https://github.com/sqlfluff/sqlfluff/pull/9491) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* ClickHouse: parse format names as names, not ~80 keywords [#9488](https://github.com/sqlfluff/sqlfluff/pull/9488) [@rfanth](https://github.com/rfanth)
* SQLite: parse explicit target aliases in INSERT and REPLACE [#9492](https://github.com/sqlfluff/sqlfluff/pull/9492) [@only-ouc](https://github.com/only-ouc)
* Postgres: Support comma-separated list in ALTER DATABASE SET (#9479) [#9490](https://github.com/sqlfluff/sqlfluff/pull/9490) [@zza369111](https://github.com/zza369111)
* Fix WarmWorkerRunner reference cycle, shared_memory leak, and add Linter.close() [#9469](https://github.com/sqlfluff/sqlfluff/pull/9469) [@shi-vy](https://github.com/shi-vy), [@cursoragent](https://github.com/cursoragent), [@shivy](https://github.com/shivy)
* Snowflake: parse typed DECLARE variables without DEFAULT [#9408](https://github.com/sqlfluff/sqlfluff/pull/9408) [@Inf1mum](https://github.com/Inf1mum)
* MySQL/MariaDB: allow FOR UPDATE/FOR SHARE after ORDER BY and LIMIT [#9448](https://github.com/sqlfluff/sqlfluff/pull/9448) [@shubhutf](https://github.com/shubhutf)
* MySQL: parse IMPORT TABLE statements [#9474](https://github.com/sqlfluff/sqlfluff/pull/9474) [@wToTw123](https://github.com/wToTw123)
* Databricks: allow IDENTIFIER() clause in FunctionNameSegment [#9450](https://github.com/sqlfluff/sqlfluff/pull/9450) [@Yaraill](https://github.com/Yaraill)
* feat(mysql): parse GRANT PROXY statements [#9459](https://github.com/sqlfluff/sqlfluff/pull/9459) [@felixgrant-wuyan](https://github.com/felixgrant-wuyan)
* MySQL: parse START GROUP_REPLICATION and STOP GROUP_REPLICATION [#9456](https://github.com/sqlfluff/sqlfluff/pull/9456) [@gedaliakliger](https://github.com/gedaliakliger)
* feat(mysql): parse LOCK TABLES and UNLOCK TABLES [#9466](https://github.com/sqlfluff/sqlfluff/pull/9466) [@felixgrant-wuyan](https://github.com/felixgrant-wuyan)
* Greenplum: parse orientation=column, external temp table and (like...) statement [#9480](https://github.com/sqlfluff/sqlfluff/pull/9480) [@sinekure-msk](https://github.com/sinekure-msk)
* refactor(rust): extract shared reflow helpers and unified result wire format [#9478](https://github.com/sqlfluff/sqlfluff/pull/9478) [@keraion](https://github.com/keraion)
* Redshift: Support GRANT/REVOKE of system privileges to/from roles [#9483](https://github.com/sqlfluff/sqlfluff/pull/9483) [@cat584](https://github.com/cat584)
* RF03: keep the table's quoting when qualifying references (fixes #8956) [#9482](https://github.com/sqlfluff/sqlfluff/pull/9482) [@mkirshad](https://github.com/mkirshad), [@claude](https://github.com/claude)
* Postgres: allow reserved keywords after the first part of a table reference [#9333](https://github.com/sqlfluff/sqlfluff/pull/9333) [@anasdahani220](https://github.com/anasdahani220)
* RF01: resolve references using the dialect's identifier casefold (fixes #8594) [#9364](https://github.com/sqlfluff/sqlfluff/pull/9364) [@mkirshad](https://github.com/mkirshad), [@claude](https://github.com/claude)
* Snowflake: parse named arguments as named_argument so CP02 checks their case [#9436](https://github.com/sqlfluff/sqlfluff/pull/9436) [@afiffathin31](https://github.com/afiffathin31)
* Jinja templater: fix unparsable SQL for dbt source/ref names with hyphens [#9439](https://github.com/sqlfluff/sqlfluff/pull/9439) [@xplowdie](https://github.com/xplowdie), [@claude](https://github.com/claude)
* CV06: don't loop on MySQL scripts ending with the client's delimiter, or split client commands [#9461](https://github.com/sqlfluff/sqlfluff/pull/9461) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Fix super-linear regex in Python templater dot-notation handling [#9473](https://github.com/sqlfluff/sqlfluff/pull/9473) [@alanmcruickshank](https://github.com/alanmcruickshank), Alan Cruickshank, [@claude](https://github.com/claude)
* perf: avoid importing pytest on startup unless already in sys.modules [#9472](https://github.com/sqlfluff/sqlfluff/pull/9472) [@keraion](https://github.com/keraion)
* feat(rust): support freshly constructed RawSegment leaves in arena_fix [#9462](https://github.com/sqlfluff/sqlfluff/pull/9462) [@keraion](https://github.com/keraion)
* feat(rust): apply leaf fixes directly on the parse arena [#9449](https://github.com/sqlfluff/sqlfluff/pull/9449) [@keraion](https://github.com/keraion)
* fix(bigquery): parse UNPIVOT with mixed bare and parenthesised column sets (#9384) [#9458](https://github.com/sqlfluff/sqlfluff/pull/9458) [@felixgrant-wuyan](https://github.com/felixgrant-wuyan)
* Fix empty dbt model compilation and trailing whitespace handling [#9129](https://github.com/sqlfluff/sqlfluff/pull/9129) [@KevinAndrewDong](https://github.com/KevinAndrewDong)
* Postgres: allow database option values as column names under RF04 [#9345](https://github.com/sqlfluff/sqlfluff/pull/9345) [@Duo-ee](https://github.com/Duo-ee)
* docs: document aligning column definitions in CREATE TABLE [#9375](https://github.com/sqlfluff/sqlfluff/pull/9375) [@vineoy](https://github.com/vineoy)
* chore(rust): clean up unnecessary dependency edges [#9447](https://github.com/sqlfluff/sqlfluff/pull/9447) [@keraion](https://github.com/keraion)
* fix(rust): span start to end in PositionMarker::from_points [#9446](https://github.com/sqlfluff/sqlfluff/pull/9446) [@keraion](https://github.com/keraion)
* Harden coverage comments for pull requests [#9440](https://github.com/sqlfluff/sqlfluff/pull/9440) [@alanmcruickshank](https://github.com/alanmcruickshank)
* feat(rust): add RsTree.from_segments and lazy arena rebuild after fixes [#9441](https://github.com/sqlfluff/sqlfluff/pull/9441) [@keraion](https://github.com/keraion)
* perf(fix): skip rebuilding unchanged subtrees in `apply_fixes` [#9434](https://github.com/sqlfluff/sqlfluff/pull/9434) [@keraion](https://github.com/keraion)
* feat: LT01 in Rust [#9390](https://github.com/sqlfluff/sqlfluff/pull/9390) [@keraion](https://github.com/keraion)
* perf(rust): route validate_segment_with_reparse through Rust parser [#9433](https://github.com/sqlfluff/sqlfluff/pull/9433) [@keraion](https://github.com/keraion)
* Db2 alter table options 2 [#9367](https://github.com/sqlfluff/sqlfluff/pull/9367) [@bekoenig](https://github.com/bekoenig)
* Postgres: support PostgreSQL 18 NOT NULL constraint clauses [#9418](https://github.com/sqlfluff/sqlfluff/pull/9418) [@arod19](https://github.com/arod19), Gemini
* fix(duckdb): parse multi-column IN subqueries [#9432](https://github.com/sqlfluff/sqlfluff/pull/9432) [@taweshaldev99](https://github.com/taweshaldev99)
* Upgrade docs dependencies to resolve remaining security alerts [#9426](https://github.com/sqlfluff/sqlfluff/pull/9426) [@alanmcruickshank](https://github.com/alanmcruickshank)
* perf(rust): build Arena directly from MatchResult with lazy atomic UUIDs [#9429](https://github.com/sqlfluff/sqlfluff/pull/9429) [@keraion](https://github.com/keraion)
* Remove unused Azure CLI and its vulnerable docs dependencies [#9430](https://github.com/sqlfluff/sqlfluff/pull/9430) [@alanmcruickshank](https://github.com/alanmcruickshank)
* feat(rust): port CP02 identifier capitalisation detection to Rust [#9419](https://github.com/sqlfluff/sqlfluff/pull/9419) [@brixtonpham](https://github.com/brixtonpham)
* fix(CV11): parenthesize shorthand casts before a subscript [#9422](https://github.com/sqlfluff/sqlfluff/pull/9422) [@neo-bumblebee-ai](https://github.com/neo-bumblebee-ai), [@cursoragent](https://github.com/cursoragent)
* TSQL: support the QUALIFY clause [#9416](https://github.com/sqlfluff/sqlfluff/pull/9416) [@m-karakus](https://github.com/m-karakus)
* feat(flink): support Flink 2.x MODEL, MATERIALIZED TABLE, EXPLAIN details, and PTF arguments [#9321](https://github.com/sqlfluff/sqlfluff/pull/9321) [@kalanyuz](https://github.com/kalanyuz)
* refactor: move semantically literal check to PositionMarker and extract CliTable [#9374](https://github.com/sqlfluff/sqlfluff/pull/9374) [@Arunarajeswarikk](https://github.com/Arunarajeswarikk), Aruna Rajeswari Kannamangalam Kamaraj
* BigQuery: Parse single-column UNPIVOT sets [#9385](https://github.com/sqlfluff/sqlfluff/pull/9385) [@hector2394](https://github.com/hector2394), [@kdw2126](https://github.com/kdw2126)
* Parser: treat a closing quote as a code boundary for keyword terminators [#9358](https://github.com/sqlfluff/sqlfluff/pull/9358) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* docs: add CV06 configuration example [#9396](https://github.com/sqlfluff/sqlfluff/pull/9396) [@Ajitjha3095](https://github.com/Ajitjha3095)
* Document maintainer roles and release responsibilities [#9407](https://github.com/sqlfluff/sqlfluff/pull/9407) [@alanmcruickshank](https://github.com/alanmcruickshank), Alan Cruickshank
* Snowflake: support FULL_TEXT search optimization method [#9421](https://github.com/sqlfluff/sqlfluff/pull/9421) [@data-24](https://github.com/data-24)
* perf(rust): batch-materialize PyRsLexer tokens to Python segments in Rust [#9415](https://github.com/sqlfluff/sqlfluff/pull/9415) [@shi-vy](https://github.com/shi-vy), [@cursoragent](https://github.com/cursoragent), [@shivy](https://github.com/shivy)
* feat(rust): port CP05 datatype capitalisation detection to Rust [#9412](https://github.com/sqlfluff/sqlfluff/pull/9412) [@brixtonpham](https://github.com/brixtonpham)
* perf(rust): materialize Python BaseSegment trees directly in Rust (apply_to_python) [#9414](https://github.com/sqlfluff/sqlfluff/pull/9414) [@shi-vy](https://github.com/shi-vy), [@cursoragent](https://github.com/cursoragent), [@shivy](https://github.com/shivy), Shivy
* Speed up PositionMarker and segment construction [#9357](https://github.com/sqlfluff/sqlfluff/pull/9357) [@shi-vy](https://github.com/shi-vy), [@cursoragent](https://github.com/cursoragent), [@shivy](https://github.com/shivy)
* refactor: split reflow into its own module [#9393](https://github.com/sqlfluff/sqlfluff/pull/9393) [@keraion](https://github.com/keraion)
* Document how to put JOIN ON on its own line [#9402](https://github.com/sqlfluff/sqlfluff/pull/9402) [@Duo-ee](https://github.com/Duo-ee)
* MySQL: parse RESET BINARY LOGS AND GTIDS [#9389](https://github.com/sqlfluff/sqlfluff/pull/9389) [@gedaliakliger](https://github.com/gedaliakliger)
* T-SQL: parse ALTER LOGIN and DROP LOGIN [#9400](https://github.com/sqlfluff/sqlfluff/pull/9400) [@ethan3011](https://github.com/ethan3011)
* T-SQL: parse CONTAINS, FREETEXT and FREETEXTTABLE [#9399](https://github.com/sqlfluff/sqlfluff/pull/9399) [@ethan3011](https://github.com/ethan3011)
* T-SQL: parse ]] inside bracketed identifiers [#9398](https://github.com/sqlfluff/sqlfluff/pull/9398) [@ethan3011](https://github.com/ethan3011)
* Oracle: parse BEQUEATH clause in CREATE VIEW [#9401](https://github.com/sqlfluff/sqlfluff/pull/9401) [@marinafrank](https://github.com/marinafrank), Marina Frank
* Simple hint consistency and speed improvements split out from #8906 [#9406](https://github.com/sqlfluff/sqlfluff/pull/9406) [@rfanth](https://github.com/rfanth), [@claude](https://github.com/claude)

## New Contributors

* [@shivy](https://github.com/shivy) made their first contribution in [#9357](https://github.com/sqlfluff/sqlfluff/pull/9357)
* [@brixtonpham](https://github.com/brixtonpham) made their first contribution in [#9412](https://github.com/sqlfluff/sqlfluff/pull/9412)
* [@data-24](https://github.com/data-24) made their first contribution in [#9421](https://github.com/sqlfluff/sqlfluff/pull/9421)
* [@Ajitjha3095](https://github.com/Ajitjha3095) made their first contribution in [#9396](https://github.com/sqlfluff/sqlfluff/pull/9396)
* [@m-karakus](https://github.com/m-karakus) made their first contribution in [#9416](https://github.com/sqlfluff/sqlfluff/pull/9416)
* [@neo-bumblebee-ai](https://github.com/neo-bumblebee-ai) made their first contribution in [#9422](https://github.com/sqlfluff/sqlfluff/pull/9422)
* [@arod19](https://github.com/arod19) made their first contribution in [#9418](https://github.com/sqlfluff/sqlfluff/pull/9418)
* [@vineoy](https://github.com/vineoy) made their first contribution in [#9375](https://github.com/sqlfluff/sqlfluff/pull/9375)
* [@KevinAndrewDong](https://github.com/KevinAndrewDong) made their first contribution in [#9129](https://github.com/sqlfluff/sqlfluff/pull/9129)
* [@felixgrant-wuyan](https://github.com/felixgrant-wuyan) made their first contribution in [#9458](https://github.com/sqlfluff/sqlfluff/pull/9458)
* [@xplowdie](https://github.com/xplowdie) made their first contribution in [#9439](https://github.com/sqlfluff/sqlfluff/pull/9439)
* [@afiffathin31](https://github.com/afiffathin31) made their first contribution in [#9436](https://github.com/sqlfluff/sqlfluff/pull/9436)
* [@mkirshad](https://github.com/mkirshad) made their first contribution in [#9364](https://github.com/sqlfluff/sqlfluff/pull/9364)
* [@anasdahani220](https://github.com/anasdahani220) made their first contribution in [#9333](https://github.com/sqlfluff/sqlfluff/pull/9333)
* [@cat584](https://github.com/cat584) made their first contribution in [#9483](https://github.com/sqlfluff/sqlfluff/pull/9483)
* [@sinekure-msk](https://github.com/sinekure-msk) made their first contribution in [#9480](https://github.com/sqlfluff/sqlfluff/pull/9480)
* [@Yaraill](https://github.com/Yaraill) made their first contribution in [#9450](https://github.com/sqlfluff/sqlfluff/pull/9450)
* [@wToTw123](https://github.com/wToTw123) made their first contribution in [#9474](https://github.com/sqlfluff/sqlfluff/pull/9474)
* [@shubhutf](https://github.com/shubhutf) made their first contribution in [#9448](https://github.com/sqlfluff/sqlfluff/pull/9448)
* [@Inf1mum](https://github.com/Inf1mum) made their first contribution in [#9408](https://github.com/sqlfluff/sqlfluff/pull/9408)
* [@zza369111](https://github.com/zza369111) made their first contribution in [#9490](https://github.com/sqlfluff/sqlfluff/pull/9490)
* [@only-ouc](https://github.com/only-ouc) made their first contribution in [#9492](https://github.com/sqlfluff/sqlfluff/pull/9492)
* [@Atlearia](https://github.com/Atlearia) made their first contribution in [#9464](https://github.com/sqlfluff/sqlfluff/pull/9464)
* [@Cap-Rehan](https://github.com/Cap-Rehan) made their first contribution in [#9468](https://github.com/sqlfluff/sqlfluff/pull/9468)
* [@GenoJ83](https://github.com/GenoJ83) made their first contribution in [#9498](https://github.com/sqlfluff/sqlfluff/pull/9498)
* [@Apakottur](https://github.com/Apakottur) made their first contribution in [#9395](https://github.com/sqlfluff/sqlfluff/pull/9395)

## [4.6.0] - 2026-12-03

## Highlights

This minor release introduces experimental dbt v2 support, speeds up linting on
large projects, and adds two opt-in rules, alongside a broad set of dialect
improvements and bug fixes.

* dbt v2 projects can now try SQLFluff through the new `sqlfluff-templater-dbt2` plugin.
  It uses render traces from dbt’s Rust renderer to map lint findings and fixes back to
  the original Jinja SQL. The integration is experimental and has been tested against dbt
  nightly `2.1.0.dev20261202`. The Jinja templater also gains the `fromyaml` and `toyaml`
  dbt helpers.
* Linting does less repeated work. SQLFluff shares parse-tree walks between rules, reuses
  rule packs across files with the same configuration, and speeds up whitespace fixes on
  large queries. Parallel Jinja runs can also reuse workers across files and lint runs.
* The Rust engine can now drive rendering and parsing. The experimental `use_rust_engine`
  setting lets Rust handle file discovery, templating dispatch, lexing and parsing. There
  is also a standalone `sqlfluff-rs` CLI for `render`, `lex` and `parse`.
* Two new rules offer additional opt-in conventions. `BQ01` lets BigQuery projects forbid
  `WITH` expressions. `TQ05` can require `BEGIN` and `END` around T-SQL `IF`, `ELSE` and
  `WHILE` bodies, with an autofix.
* INI configuration and `.sqlfluffignore` files are now read as UTF-8. This fixes problems
  with non-ASCII paths on Windows. If you have configuration or ignore files saved in a
  legacy encoding, resave them as UTF-8 before upgrading.

Beyond that, PostgreSQL gains `JSON_TABLE` and event triggers, Snowflake gains notebook
and compute pool statements, DuckDB gains `ATTACH` and `DETACH` and recursive CTEs with
`USING KEY`, and Flink gains `INSERT OVERWRITE` and `CREATE TABLE AS`. Autofix changes
keep `ST07` from rewriting joins where it would change the query results, and prevent
edits to Jinja loop bodies when only some iterations need the fix. `LT02` now indents
`INSERT` targets and `VALUES` rows one level deeper.

This release also includes first-time contributions from **fifty-nine** new contributors.
Thank you all for your contributions. 🏆

## What’s Changed

* Preserve dbt2 source slices after unanchored render output [#9404](https://github.com/sqlfluff/sqlfluff/pull/9404) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add experimental dbt v2 templater using upstream render traces [#8854](https://github.com/sqlfluff/sqlfluff/pull/8854) [@alanmcruickshank](https://github.com/alanmcruickshank), [@dataders](https://github.com/dataders), [@cubic-dev-ai[bot]](https://github.com/apps/cubic-dev-ai)
* Add CODEOWNERS for release-sensitive files [#9391](https://github.com/sqlfluff/sqlfluff/pull/9391) [@alanmcruickshank](https://github.com/alanmcruickshank), Alan Cruickshank, [@cubic-dev-ai[bot]](https://github.com/apps/cubic-dev-ai)
* Databricks: support Delta table maintenance statements [#8934](https://github.com/sqlfluff/sqlfluff/pull/8934) [@taslater](https://github.com/taslater), [@claude](https://github.com/claude)
* build(deps): bump node-forge from 1.4.3 to 1.4.4 in /docsv [#9387](https://github.com/sqlfluff/sqlfluff/pull/9387) [@dependabot[bot]](https://github.com/apps/dependabot)
* build(deps): bump minimatch from 11.0.4 to 11.0.10 in /docsv [#9386](https://github.com/sqlfluff/sqlfluff/pull/9386) [@dependabot[bot]](https://github.com/apps/dependabot)
* ci(rust): check documentation [#9365](https://github.com/sqlfluff/sqlfluff/pull/9365) [@taweshaldev99](https://github.com/taweshaldev99)
* feat(rust): build the reflow sequence over the arena [#9377](https://github.com/sqlfluff/sqlfluff/pull/9377) [@keraion](https://github.com/keraion)
* refactor: small readability changes in reference matching, LintFix and Linter [#9372](https://github.com/sqlfluff/sqlfluff/pull/9372) [@Arunarajeswarikk](https://github.com/Arunarajeswarikk), Aruna Rajeswari Kannamangalam Kamaraj
* T-SQL: Parse quoted SET FIPS_FLAGGER levels [#9376](https://github.com/sqlfluff/sqlfluff/pull/9376) [@tm-333](https://github.com/tm-333)
* T-SQL: parse EXTERNAL MODEL statements and AI_GENERATE_EMBEDDINGS [#9366](https://github.com/sqlfluff/sqlfluff/pull/9366) [@ethan3011](https://github.com/ethan3011)
* RF06: keep a space between an unquoted name and a word next to it [#9356](https://github.com/sqlfluff/sqlfluff/pull/9356) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* MySQL: parse RESET REPLICA [#9361](https://github.com/sqlfluff/sqlfluff/pull/9361) [@gedaliakliger](https://github.com/gedaliakliger)
* refactor: share ignore_words parsing via BaseRule.ignore_words_list [#9373](https://github.com/sqlfluff/sqlfluff/pull/9373) [@Arunarajeswarikk](https://github.com/Arunarajeswarikk), Aruna Rajeswari Kannamangalam Kamaraj
* fix(reflow): keep alignment coordinate spaces consistent [#9382](https://github.com/sqlfluff/sqlfluff/pull/9382) [@keraion](https://github.com/keraion)
* feat(flink): support SHOW, DESCRIBE, DROP, session, module, jar, job, CALL, and ANALYZE statements [#9378](https://github.com/sqlfluff/sqlfluff/pull/9378) [@kalanyuz](https://github.com/kalanyuz)
* build(deps): bump cross-spawn from 7.0.6 to 7.1.2 in /docsv [#9381](https://github.com/sqlfluff/sqlfluff/pull/9381) [@dependabot[bot]](https://github.com/apps/dependabot)
* build(deps): bump the github-actions group with 3 updates [#9379](https://github.com/sqlfluff/sqlfluff/pull/9379) [@dependabot[bot]](https://github.com/apps/dependabot)
* feat(db2): support table partitioning in CREATE TABLE [#9156](https://github.com/sqlfluff/sqlfluff/pull/9156) [@bekoenig](https://github.com/bekoenig)
* docs: fix "above"/"below" references that point to other pages [#9360](https://github.com/sqlfluff/sqlfluff/pull/9360) [@anuragb-gif](https://github.com/anuragb-gif), [@claude](https://github.com/claude)
* Postgres: allow hex, octal and binary integers in SET STATISTICS [#9359](https://github.com/sqlfluff/sqlfluff/pull/9359) [@Shah-Aayush](https://github.com/Shah-Aayush)
* RF06: keep the quotes on a keyword used as a function name, like "time" [#9352](https://github.com/sqlfluff/sqlfluff/pull/9352) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Postgres: parse the name in DROP FUNCTION and the AGGREGATE statements as a function name [#9353](https://github.com/sqlfluff/sqlfluff/pull/9353) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* fix(rust): preserve Anything grammar flags [#9354](https://github.com/sqlfluff/sqlfluff/pull/9354) [@taweshaldev99](https://github.com/taweshaldev99)
* Postgres: support SET STATISTICS DEFAULT and negative targets [#9326](https://github.com/sqlfluff/sqlfluff/pull/9326) [@Shah-Aayush](https://github.com/Shah-Aayush)
* Postgres: parse GRANT role membership options (WITH INHERIT/SET/ADMIN TRUE|FALSE) [#9132](https://github.com/sqlfluff/sqlfluff/pull/9132) [@Shah-Aayush](https://github.com/Shah-Aayush)
* Redshift: parse ALTER TABLE ADD COLUMN attributes in any order (#9339) [#9346](https://github.com/sqlfluff/sqlfluff/pull/9346) [@Duo-ee](https://github.com/Duo-ee)
* AL05: don't remove table aliases that have a column list [#9347](https://github.com/sqlfluff/sqlfluff/pull/9347) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* fix(rust): CP rules describe the case consistent resolved to [#9342](https://github.com/sqlfluff/sqlfluff/pull/9342) [@keraion](https://github.com/keraion)
* test: run the YAML rule cases with Rust rules and check parity with Python [#9343](https://github.com/sqlfluff/sqlfluff/pull/9343) [@keraion](https://github.com/keraion)
* Snowflake: parse CREATE, ALTER, and DROP DATABASE ROLE and APPLICATION ROLE [#9214](https://github.com/sqlfluff/sqlfluff/pull/9214) [@YK-03](https://github.com/YK-03)
* MySQL: parse START REPLICA and STOP REPLICA [#9331](https://github.com/sqlfluff/sqlfluff/pull/9331) [@gedaliakliger](https://github.com/gedaliakliger)
* fix(rust): keep a template placeholder's source text in the arena [#9341](https://github.com/sqlfluff/sqlfluff/pull/9341) [@keraion](https://github.com/keraion)
* perf: cache select statement analysis per segment [#9338](https://github.com/sqlfluff/sqlfluff/pull/9338) [@keraion](https://github.com/keraion)
* Speed up DepthMap construction and ReflowBlock config resolution [#9285](https://github.com/sqlfluff/sqlfluff/pull/9285) [@shi-vy](https://github.com/shi-vy), Shivy
* CV11: keep AT TIME ZONE after a rewritten cast [#9349](https://github.com/sqlfluff/sqlfluff/pull/9349) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* docs: Add grammar-review skill for dialect PR reviews [#9166](https://github.com/sqlfluff/sqlfluff/pull/9166) [@keraion](https://github.com/keraion)
* feat(db2): support ALTER TABLE column and constraint actions [#9141](https://github.com/sqlfluff/sqlfluff/pull/9141) [@bekoenig](https://github.com/bekoenig)
* perf: share one tree walk between seeker crawlers [#9337](https://github.com/sqlfluff/sqlfluff/pull/9337) [@keraion](https://github.com/keraion)
* perf: reuse rulepack across files with the same rules config [#9336](https://github.com/sqlfluff/sqlfluff/pull/9336) [@keraion](https://github.com/keraion)
* docs: fix minor typos in config and reflow comments [#9335](https://github.com/sqlfluff/sqlfluff/pull/9335) [@gathre](https://github.com/gathre)
* Postgres: parse SQL/JSON query function clauses [#9289](https://github.com/sqlfluff/sqlfluff/pull/9289) [@m86hussein](https://github.com/m86hussein), [@Copilot](https://github.com/Copilot)
* feat(flink): support ALTER TABLE, CATALOG, DATABASE, FUNCTION, and VIEW statements [#9320](https://github.com/sqlfluff/sqlfluff/pull/9320) [@kalanyuz](https://github.com/kalanyuz)
* Teradata: parse CREATE TABLE AS a table reference (#9313) [#9322](https://github.com/sqlfluff/sqlfluff/pull/9322) [@Ho3pLi](https://github.com/Ho3pLi)
* Postgres: lex hexadecimal, octal and binary integer literals [#9183](https://github.com/sqlfluff/sqlfluff/pull/9183) [@Shah-Aayush](https://github.com/Shah-Aayush)
* Don't apply a code fix to a Jinja loop body that only some iterations need [#9206](https://github.com/sqlfluff/sqlfluff/pull/9206) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* T-SQL: parse WITH XMLNAMESPACES [#9315](https://github.com/sqlfluff/sqlfluff/pull/9315) [@ethan3011](https://github.com/ethan3011)
* T-SQL: parse ALTER DATABASE file and filegroup options [#9316](https://github.com/sqlfluff/sqlfluff/pull/9316) [@ethan3011](https://github.com/ethan3011)
* feat(flink): support INSERT OVERWRITE/PARTITION, CTAS/RTAS, STRUCTURED, and WITH ORDINALITY [#9319](https://github.com/sqlfluff/sqlfluff/pull/9319) [@kalanyuz](https://github.com/kalanyuz)
* T-SQL: parse CREATE, ALTER and DROP EVENT SESSION [#9325](https://github.com/sqlfluff/sqlfluff/pull/9325) [@ethan3011](https://github.com/ethan3011)
* Snowflake: parse image repository statements [#9327](https://github.com/sqlfluff/sqlfluff/pull/9327) [@bnspopi](https://github.com/bnspopi), [@claude](https://github.com/claude)
* Postgres: use the documented ALTER TABLE syntax for enabling rules [#9329](https://github.com/sqlfluff/sqlfluff/pull/9329) [@Duo-ee](https://github.com/Duo-ee)
* Docs: show how to skip indentation for selected clauses [#9330](https://github.com/sqlfluff/sqlfluff/pull/9330) [@Duo-ee](https://github.com/Duo-ee)
* T-SQL: parse definition as a column name again [#9318](https://github.com/sqlfluff/sqlfluff/pull/9318) [@ethan3011](https://github.com/ethan3011)
* fix(ST10): limit exemptions to SQLite random functions [#9073](https://github.com/sqlfluff/sqlfluff/pull/9073) [@hector2394](https://github.com/hector2394)
* Oracle: parse sqlplus WHENEVER statement [#9251](https://github.com/sqlfluff/sqlfluff/pull/9251) [@marinafrank](https://github.com/marinafrank), Marina Frank
* DuckDB: support clauses following FROM-first queries [#9288](https://github.com/sqlfluff/sqlfluff/pull/9288) [@Cyber-Marty](https://github.com/Cyber-Marty)
* T-SQL: parse SET STATISTICS with more than one option [#9311](https://github.com/sqlfluff/sqlfluff/pull/9311) [@ethan3011](https://github.com/ethan3011)
* MySQL: parse INSTALL COMPONENT and UNINSTALL COMPONENT [#9312](https://github.com/sqlfluff/sqlfluff/pull/9312) [@gedaliakliger](https://github.com/gedaliakliger)
* Read ini config and .sqlfluffignore files as UTF-8 [#9310](https://github.com/sqlfluff/sqlfluff/pull/9310) [@ethan3011](https://github.com/ethan3011)
* fix(oracle): parse division inside CREATE VIEW bodies [#8868](https://github.com/sqlfluff/sqlfluff/pull/8868) [@Duo-ee](https://github.com/Duo-ee), adenyoung, Duo-ee
* Reuse unchanged ReflowPoint instances and avoid quadratic result copies during respacing [#9284](https://github.com/sqlfluff/sqlfluff/pull/9284) [@shi-vy](https://github.com/shi-vy), Shivy
* feat(bigquery): add BQ01 to forbid WITH expressions [#9146](https://github.com/sqlfluff/sqlfluff/pull/9146) [@Duo-ee](https://github.com/Duo-ee)
* Snowflake: parse EXTERNAL ACCESS INTEGRATION statements [#9309](https://github.com/sqlfluff/sqlfluff/pull/9309) [@bnspopi](https://github.com/bnspopi), [@claude](https://github.com/claude)
* fix(rust): parser gap and terminator parity with Python [#9295](https://github.com/sqlfluff/sqlfluff/pull/9295) [@keraion](https://github.com/keraion)
* Snowflake: parse Snowpipe Streaming COPY sources [#9275](https://github.com/sqlfluff/sqlfluff/pull/9275) [@shi-vy](https://github.com/shi-vy), Shivy
* Postgres: Parse TABLE statements [#9290](https://github.com/sqlfluff/sqlfluff/pull/9290) [@Sam-Razavi](https://github.com/Sam-Razavi)
* Snowflake: Support ALTER, EXECUTE and DROP NOTEBOOK [#9301](https://github.com/sqlfluff/sqlfluff/pull/9301) [@rehqureshi](https://github.com/rehqureshi), [@claude](https://github.com/claude)
* Fix missing f-string prefix in AM04 debug log [#9297](https://github.com/sqlfluff/sqlfluff/pull/9297) [@Pratik-3706](https://github.com/Pratik-3706)
* MySQL: parse INSTALL PLUGIN and UNINSTALL PLUGIN [#9302](https://github.com/sqlfluff/sqlfluff/pull/9302) [@gedaliakliger](https://github.com/gedaliakliger)
* Snowflake: parse compute pool statements [#9307](https://github.com/sqlfluff/sqlfluff/pull/9307) [@bnspopi](https://github.com/bnspopi), [@claude](https://github.com/claude)
* fix(clickhouse): stop CP02 from recasing identifiers [#9303](https://github.com/sqlfluff/sqlfluff/pull/9303) [@Cayan](https://github.com/Cayan)
* fix(ST04): preserve case-sensitive CASE operands [#9019](https://github.com/sqlfluff/sqlfluff/pull/9019) [@hector2394](https://github.com/hector2394), [@peterbud](https://github.com/peterbud)
* fix(rust): intern indent-config keys instead of leaking them per parse [#9273](https://github.com/sqlfluff/sqlfluff/pull/9273) [@keraion](https://github.com/keraion)
* Databricks: stop LT01 adding a space before IDENTIFIER brackets [#9280](https://github.com/sqlfluff/sqlfluff/pull/9280) [@Arsh624](https://github.com/Arsh624)
* Snowflake: parse DESCRIBE for seven more object types [#9286](https://github.com/sqlfluff/sqlfluff/pull/9286) [@bnspopi](https://github.com/bnspopi), [@claude](https://github.com/claude)
* Snowflake: parse CREATE INTERACTIVE TABLE [#9276](https://github.com/sqlfluff/sqlfluff/pull/9276) [@shi-vy](https://github.com/shi-vy), Shivy
* Snowflake: parse SHOW for five more object types [#9282](https://github.com/sqlfluff/sqlfluff/pull/9282) [@bnspopi](https://github.com/bnspopi), [@claude](https://github.com/claude)
* fix(RF03): don't qualify references to an outer UNNEST alias [#9139](https://github.com/sqlfluff/sqlfluff/pull/9139) [@SAMARTHJAISWAL](https://github.com/SAMARTHJAISWAL)
* Snowflake: parse EXECUTE ALERT, DESCRIBE ALERT and SHOW ALERTS [#9281](https://github.com/sqlfluff/sqlfluff/pull/9281) [@bnspopi](https://github.com/bnspopi), [@claude](https://github.com/claude)
* TSQL: add opt-in rule TQ05 for BEGIN/END around IF, ELSE and WHILE bodies [#9235](https://github.com/sqlfluff/sqlfluff/pull/9235) [@Avavaziri](https://github.com/Avavaziri), [@claude](https://github.com/claude)
* Databricks: support COPY INTO, LIST and schema evolution on INSERT and MERGE [#8861](https://github.com/sqlfluff/sqlfluff/pull/8861) [@taslater](https://github.com/taslater), [@claude](https://github.com/claude)
* SQLite: make the column type optional in a column definition [#9240](https://github.com/sqlfluff/sqlfluff/pull/9240) [@InnoxCodes](https://github.com/InnoxCodes)
* LT12: don't add a trailing newline to an empty file [#9231](https://github.com/sqlfluff/sqlfluff/pull/9231) [@Raed2180416](https://github.com/Raed2180416)
* SQLite: parse indexed columns in PRIMARY KEY and UNIQUE table constraints [#9241](https://github.com/sqlfluff/sqlfluff/pull/9241) [@InnoxCodes](https://github.com/InnoxCodes)
* Raise NotImplementedError in handle_respace__inline_without_space [#9259](https://github.com/sqlfluff/sqlfluff/pull/9259) [@Pratik-3706](https://github.com/Pratik-3706)
* Postgres: parse CREATE, ALTER and DROP OPERATOR CLASS [#9247](https://github.com/sqlfluff/sqlfluff/pull/9247) [@nilay-v3rma](https://github.com/nilay-v3rma)
* Postgres: Parse DEFAULT VALUES and OVERRIDING in MERGE INSERT [#9253](https://github.com/sqlfluff/sqlfluff/pull/9253) [@Sam-Razavi](https://github.com/Sam-Razavi)
* MySQL: parse RENAME USER [#9228](https://github.com/sqlfluff/sqlfluff/pull/9228) [@gedaliakliger](https://github.com/gedaliakliger)
* Fix typed scalars passed to the configuration API [#9244](https://github.com/sqlfluff/sqlfluff/pull/9244) [@shi-vy](https://github.com/shi-vy), Shivy
* Snowflake: parse ALTER, DROP and DESCRIBE NETWORK RULE [#9268](https://github.com/sqlfluff/sqlfluff/pull/9268) [@bnspopi](https://github.com/bnspopi), [@claude](https://github.com/claude)
* Enhance dialect error handling and update comments [#9270](https://github.com/sqlfluff/sqlfluff/pull/9270) [@suseesuresh2007](https://github.com/suseesuresh2007)
* DuckDB: parse a percentage in LIMIT [#9250](https://github.com/sqlfluff/sqlfluff/pull/9250) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* DuckDB: parse version-pinned extension installs [#9274](https://github.com/sqlfluff/sqlfluff/pull/9274) [@RogueTex](https://github.com/RogueTex)
* LT01: don't respace SparkSQL and Databricks named parameter markers [#9030](https://github.com/sqlfluff/sqlfluff/pull/9030) [@Arsh624](https://github.com/Arsh624)
* fix(linter): retain rule failures in templated areas [#9084](https://github.com/sqlfluff/sqlfluff/pull/9084) [@hector2394](https://github.com/hector2394), Shivy
* perf: share file config per directory [#9278](https://github.com/sqlfluff/sqlfluff/pull/9278) [@keraion](https://github.com/keraion)
* docs: add Human Voice AI contribution policy [#8675](https://github.com/sqlfluff/sqlfluff/pull/8675) [@keraion](https://github.com/keraion)
* DuckDB: parse the ATTACH and DETACH statements [#8943](https://github.com/sqlfluff/sqlfluff/pull/8943) [@adhavan18](https://github.com/adhavan18), [@peterbud](https://github.com/peterbud)
* Snowflake: parse regional S3 stage and COPY locations [#9243](https://github.com/sqlfluff/sqlfluff/pull/9243) [@shi-vy](https://github.com/shi-vy), Shivy
* Fix Rust trailing comment span in greedy sequence recovery [#9245](https://github.com/sqlfluff/sqlfluff/pull/9245) [@shi-vy](https://github.com/shi-vy), Shivy
* fix(bigquery): resolve the remaining unresolved grammar references [#9242](https://github.com/sqlfluff/sqlfluff/pull/9242) [@Daniel-Kav](https://github.com/Daniel-Kav), [@claude](https://github.com/claude)
* Snowflake: parse SHOW, DESCRIBE and UNDROP for dynamic tables [#9262](https://github.com/sqlfluff/sqlfluff/pull/9262) [@bnspopi](https://github.com/bnspopi), [@claude](https://github.com/claude)
* AL10: only require derived table aliases where the dialect does [#9125](https://github.com/sqlfluff/sqlfluff/pull/9125) [@Cayan](https://github.com/Cayan)
* Fix x86 wheel CI by pinning Ubuntu 24.04 [#9266](https://github.com/sqlfluff/sqlfluff/pull/9266) [@peterbud](https://github.com/peterbud)
* T-SQL: parse ALTER COLUMN ADD/DROP options, including dynamic data masking [#9238](https://github.com/sqlfluff/sqlfluff/pull/9238) [@Avavaziri](https://github.com/Avavaziri), [@claude](https://github.com/claude)
* T-SQL: parse ADD and DROP SENSITIVITY CLASSIFICATION [#9237](https://github.com/sqlfluff/sqlfluff/pull/9237) [@Avavaziri](https://github.com/Avavaziri), [@claude](https://github.com/claude)
* feat(db2): support CREATE/DROP ALIAS and SYNONYM [#9142](https://github.com/sqlfluff/sqlfluff/pull/9142) [@bekoenig](https://github.com/bekoenig)
* Postgres: use RoleSpecificationGrammar in ALTER CONVERSION [#9217](https://github.com/sqlfluff/sqlfluff/pull/9217) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Postgres, DuckDB: lex ^@ as the starts-with operator [#9216](https://github.com/sqlfluff/sqlfluff/pull/9216) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* fix: recognize dbt BigQuery max partition in RF01 [#8849](https://github.com/sqlfluff/sqlfluff/pull/8849) [@mvanhorn](https://github.com/mvanhorn)
* Fix Rust OneOf zero-token candidate selection [#9239](https://github.com/sqlfluff/sqlfluff/pull/9239) [@taweshaldev99](https://github.com/taweshaldev99)
* Speed up TemplatedFile raw slice lookups with bisect [#9234](https://github.com/sqlfluff/sqlfluff/pull/9234) [@shi-vy](https://github.com/shi-vy), Shivy
* Postgres: parse CREATE, ALTER and DROP OPERATOR FAMILY [#9220](https://github.com/sqlfluff/sqlfluff/pull/9220) [@milonithakkar](https://github.com/milonithakkar)
* T-SQL: parse APPROX_PERCENTILE_CONT and APPROX_PERCENTILE_DISC [#9227](https://github.com/sqlfluff/sqlfluff/pull/9227) [@AzalHoseinian](https://github.com/AzalHoseinian), [@claude](https://github.com/claude)
* fix(postgres): remove ICU and LIBC from unreserved keywords [#9223](https://github.com/sqlfluff/sqlfluff/pull/9223) [@yash-yeole](https://github.com/yash-yeole)
* Snowflake: Support CREATE NOTEBOOK [#9222](https://github.com/sqlfluff/sqlfluff/pull/9222) [@rehqureshi](https://github.com/rehqureshi)
* MySQL: parse CREATE ROLE, DROP ROLE and DROP USER with a list of names [#9215](https://github.com/sqlfluff/sqlfluff/pull/9215) [@gedaliakliger](https://github.com/gedaliakliger)
* AL05: keep a DuckDB alias that's used to read a struct field [#9213](https://github.com/sqlfluff/sqlfluff/pull/9213) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Postgres: use one grammar for a role in OWNER TO and similar clauses [#9207](https://github.com/sqlfluff/sqlfluff/pull/9207) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Postgres: parse CREATE DATABASE strategy and locale provider options [#9212](https://github.com/sqlfluff/sqlfluff/pull/9212) [@YK-03](https://github.com/YK-03)
* fix(postgres): parse parenthesised CLUSTER options [#9205](https://github.com/sqlfluff/sqlfluff/pull/9205) [@Duo-ee](https://github.com/Duo-ee)
* Snowflake: Support LOAD_MODE in COPY INTO <table> [#9195](https://github.com/sqlfluff/sqlfluff/pull/9195) [@harshalpawar2810](https://github.com/harshalpawar2810)
* Postgres: parse CREATE, ALTER and DROP CONVERSION [#9200](https://github.com/sqlfluff/sqlfluff/pull/9200) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Postgres: parse WITHOUT OVERLAPS in PRIMARY KEY and UNIQUE constraints [#9164](https://github.com/sqlfluff/sqlfluff/pull/9164) [@ARAYN7011](https://github.com/ARAYN7011), [@claude](https://github.com/claude)
* Snowflake: Support IPADDRESS data type [#9196](https://github.com/sqlfluff/sqlfluff/pull/9196) [@harshalpawar2810](https://github.com/harshalpawar2810)
* fix(bigquery): replace inherited ANSI DCL with BigQuery GRANT/REVOKE grammar [#9169](https://github.com/sqlfluff/sqlfluff/pull/9169) [@Daniel-Kav](https://github.com/Daniel-Kav), [@claude](https://github.com/claude)
* MySQL: Allow CHECK TABLE and CHECKSUM TABLE without options [#9193](https://github.com/sqlfluff/sqlfluff/pull/9193) [@555aaditya](https://github.com/555aaditya)
* Snowflake: parse qualified application role names in GRANT APPLICATION ROLE [#9199](https://github.com/sqlfluff/sqlfluff/pull/9199) [@shi-vy](https://github.com/shi-vy), [@claude](https://github.com/claude), Shivy
* Postgres: parse CREATE DOMAIN with DEFAULT or COLLATE after the constraints [#9202](https://github.com/sqlfluff/sqlfluff/pull/9202) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Snowflake: parse empty IP lists in CREATE and ALTER NETWORK POLICY [#9197](https://github.com/sqlfluff/sqlfluff/pull/9197) [@shi-vy](https://github.com/shi-vy), [@claude](https://github.com/claude), Shivy
* Postgres: parse ALTER LARGE OBJECT and COMMENT ON LARGE OBJECT [#9201](https://github.com/sqlfluff/sqlfluff/pull/9201) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Snowflake: parse ALTER USER SET TAG and UNSET TAG [#9198](https://github.com/sqlfluff/sqlfluff/pull/9198) [@shi-vy](https://github.com/shi-vy), [@claude](https://github.com/claude), Shivy
* Fix clearing inherited placeholder matchers with None [#8871](https://github.com/sqlfluff/sqlfluff/pull/8871) [@sugarzzzcccsss](https://github.com/sugarzzzcccsss)
* Postgres: lex # and parse it as the bitwise XOR operator [#9189](https://github.com/sqlfluff/sqlfluff/pull/9189) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Postgres: parse DROP ROLE, USER and GROUP with a list of roles, and ALTER GROUP [#9191](https://github.com/sqlfluff/sqlfluff/pull/9191) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Postgres: parse CREATE, ALTER and DROP TEXT SEARCH DICTIONARY, PARSER and TEMPLATE [#9192](https://github.com/sqlfluff/sqlfluff/pull/9192) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Postgres: parse ALTER COLLATION [#9190](https://github.com/sqlfluff/sqlfluff/pull/9190) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Postgres: parse ALTER and DROP OPERATOR, and operators in COMMENT ON [#9188](https://github.com/sqlfluff/sqlfluff/pull/9188) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* fix(ST01): preserve comments when removing redundant ELSE NULL (#8562) [#9184](https://github.com/sqlfluff/sqlfluff/pull/9184) [@v3ravani](https://github.com/v3ravani)
* Postgres: parse STORAGE and COMPRESSION in column definitions [#8968](https://github.com/sqlfluff/sqlfluff/pull/8968) [@Shah-Aayush](https://github.com/Shah-Aayush)
* Snowflake: parse MATCH_RECOGNIZE patterns that mix concatenation and | [#9187](https://github.com/sqlfluff/sqlfluff/pull/9187) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* RF06: keep the quotes on a name the lexer reads as a number, like "1E5" [#9186](https://github.com/sqlfluff/sqlfluff/pull/9186) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Postgres: keep operator names in one piece, and parse CREATE OPERATOR as pg_dump writes it [#9179](https://github.com/sqlfluff/sqlfluff/pull/9179) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* fix(rules): make noqa matching OS-independent (#9005) [#9085](https://github.com/sqlfluff/sqlfluff/pull/9085) [@v3ravani](https://github.com/v3ravani)
* fix(snowflake): support DATA_METRIC_SCHEDULE in CREATE/DEFINE VIEW and DYNAMIC TABLE [#9185](https://github.com/sqlfluff/sqlfluff/pull/9185) [@Duo-ee](https://github.com/Duo-ee)
* fix(snowflake): remove unsupported CAST/trigger statements and FETCH ... WITH TIES [#9178](https://github.com/sqlfluff/sqlfluff/pull/9178) [@Daniel-Kav](https://github.com/Daniel-Kav), [@claude](https://github.com/claude)
* RF06: keep the quotes on a keyword used as a type name, like "char" [#9180](https://github.com/sqlfluff/sqlfluff/pull/9180) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* LT01: don't break quantifiers in MATCH_RECOGNIZE pattern groups [#9182](https://github.com/sqlfluff/sqlfluff/pull/9182) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* fix(postgres): stop treating provider as a keyword [#8870](https://github.com/sqlfluff/sqlfluff/pull/8870) [@Duo-ee](https://github.com/Duo-ee), adenyoung
* RF03: don't unqualify correlated references in DML subqueries [#9081](https://github.com/sqlfluff/sqlfluff/pull/9081) [@aaryagodbole](https://github.com/aaryagodbole)
* Snowflake: parse object and session parameters in CREATE USER [#9181](https://github.com/sqlfluff/sqlfluff/pull/9181) [@shi-vy](https://github.com/shi-vy), [@claude](https://github.com/claude), Shivy
* Postgres: parse ALTER and DROP USER MAPPING [#9177](https://github.com/sqlfluff/sqlfluff/pull/9177) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* fix(rust): fold RawSegment subclass matches into one raw in MatchResult::apply [#9106](https://github.com/sqlfluff/sqlfluff/pull/9106) [@keraion](https://github.com/keraion)
* feat(rust): store parser metadata in the arena and expose it on RsHandle [#9041](https://github.com/sqlfluff/sqlfluff/pull/9041) [@keraion](https://github.com/keraion)
* fix(rust): generate dialects from checkout in isolated builds (#9148) [#9149](https://github.com/sqlfluff/sqlfluff/pull/9149) [@taweshaldev99](https://github.com/taweshaldev99)
* Fix RF02 matching of JOIN USING column names [#9157](https://github.com/sqlfluff/sqlfluff/pull/9157) [@sanidhyasaluja](https://github.com/sanidhyasaluja)
* fix(config): reject unknown encodings with a clean config error [#9163](https://github.com/sqlfluff/sqlfluff/pull/9163) [@kavyalavti](https://github.com/kavyalavti), [@claude](https://github.com/claude), kavyalavti
* CI: start pure-python tests without waiting on the wheel, use 4 xdist workers [#9176](https://github.com/sqlfluff/sqlfluff/pull/9176) [@WittierDinosaur](https://github.com/WittierDinosaur), [@claude](https://github.com/claude), Danny Jones
* CI: only build release wheels on push, schedule and dispatch [#9175](https://github.com/sqlfluff/sqlfluff/pull/9175) [@WittierDinosaur](https://github.com/WittierDinosaur), [@claude](https://github.com/claude), Danny Jones
* Test PostgreSQL whole-row function arguments in RF02 [#8886](https://github.com/sqlfluff/sqlfluff/pull/8886) [@zhangxinyao88](https://github.com/zhangxinyao88)
* Test configured Python libraries inside Jinja macros [#8975](https://github.com/sqlfluff/sqlfluff/pull/8975) [@zhangxinyao88](https://github.com/zhangxinyao88)
* Oracle: parse alternative quoted literals [#9152](https://github.com/sqlfluff/sqlfluff/pull/9152) [@iyuzhang](https://github.com/iyuzhang)
* DuckDB: parse CREATE SECRET and DROP SECRET [#9155](https://github.com/sqlfluff/sqlfluff/pull/9155) [@LuciferAksh](https://github.com/LuciferAksh)
* Snowflake: stop LT01 adding a space between VECTOR and its parameters [#9167](https://github.com/sqlfluff/sqlfluff/pull/9167) [@shi-vy](https://github.com/shi-vy), [@claude](https://github.com/claude), Shivy
* ST07: don't rewrite USING when it would change the query [#9133](https://github.com/sqlfluff/sqlfluff/pull/9133) [@Duo-ee](https://github.com/Duo-ee)
* Postgres: parse quoted and reserved option names in OPTIONS [#9165](https://github.com/sqlfluff/sqlfluff/pull/9165) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* feat(rust): carry class_type, casefold, trim_start and block_uuid on parser nodes [#9040](https://github.com/sqlfluff/sqlfluff/pull/9040) [@keraion](https://github.com/keraion)
* Snowflake: support ORDER BY ALL [#9158](https://github.com/sqlfluff/sqlfluff/pull/9158) [@PantelisTsagkas](https://github.com/PantelisTsagkas)
* feat: warm worker runner for persistent parallel templating [#8873](https://github.com/sqlfluff/sqlfluff/pull/8873) [@Duo-ee](https://github.com/Duo-ee)
* Fix typos and improve readability in doc's layout "Aligned Element" section. [#9159](https://github.com/sqlfluff/sqlfluff/pull/9159) [@d-daemon](https://github.com/d-daemon)
* SQLite: parse Tcl-style dollar parameters [#9154](https://github.com/sqlfluff/sqlfluff/pull/9154) [@iyuzhang](https://github.com/iyuzhang)
* Postgres: parse CREATE and DROP ACCESS METHOD [#9136](https://github.com/sqlfluff/sqlfluff/pull/9136) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Databricks: parse CREATE PROCEDURE with an empty parameter list [#9119](https://github.com/sqlfluff/sqlfluff/pull/9119) [@NielsZeilemaker](https://github.com/NielsZeilemaker), [@claude](https://github.com/claude)
* Postgres: parse ALTER and DROP SERVER [#9138](https://github.com/sqlfluff/sqlfluff/pull/9138) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Postgres: parse ALTER and DROP ROUTINE [#9137](https://github.com/sqlfluff/sqlfluff/pull/9137) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Test literal quotes in custom placeholder regexes [#9039](https://github.com/sqlfluff/sqlfluff/pull/9039) [@zhangxinyao88](https://github.com/zhangxinyao88)
* feat(postgres): parse PERIOD in temporal foreign keys [#9150](https://github.com/sqlfluff/sqlfluff/pull/9150) [@sxwangsxwang1](https://github.com/sxwangsxwang1)
* SQLite: accept identifier values in PRAGMA assignments [#9153](https://github.com/sqlfluff/sqlfluff/pull/9153) [@iyuzhang](https://github.com/iyuzhang)
* Postgres: parse GRANT/REVOKE of MAINTAIN and ON PARAMETER privileges [#9145](https://github.com/sqlfluff/sqlfluff/pull/9145) [@chaitanyachaudhary30](https://github.com/chaitanyachaudhary30), [@claude](https://github.com/claude)
* Postgres: parse CREATE and DROP TRANSFORM [#9140](https://github.com/sqlfluff/sqlfluff/pull/9140) [@Rajatendu1](https://github.com/Rajatendu1)
* T-SQL: Support BACKUP, CHECKPOINT, EXECUTE AS and REVERT [#9147](https://github.com/sqlfluff/sqlfluff/pull/9147) [@555aaditya](https://github.com/555aaditya)
* Fix LT01 silently skipping files with templated whitespace [#9077](https://github.com/sqlfluff/sqlfluff/pull/9077) [@shi-vy](https://github.com/shi-vy), [@claude](https://github.com/claude), Shivy
* fix(cli): normalize GitLab report paths relative to the working directory [#9080](https://github.com/sqlfluff/sqlfluff/pull/9080) [@hector2394](https://github.com/hector2394), [@vladosskins178](https://github.com/vladosskins178)
* fix(cli): report skipped input in render instead of crashing [#9066](https://github.com/sqlfluff/sqlfluff/pull/9066) [@lss680455-create](https://github.com/lss680455-create)
* fix(ansi): add FORMATS and POLICIES unreserved keywords for access schema plural object grammar [#8900](https://github.com/sqlfluff/sqlfluff/pull/8900) [@Pyhroff](https://github.com/Pyhroff)
* feat(db2): support CREATE and ALTER SEQUENCE options [#9144](https://github.com/sqlfluff/sqlfluff/pull/9144) [@bekoenig](https://github.com/bekoenig)
* feat(db2): support identity and generated columns [#9143](https://github.com/sqlfluff/sqlfluff/pull/9143) [@bekoenig](https://github.com/bekoenig)
* feat(db2): support CREATE TABLE table options [#9049](https://github.com/sqlfluff/sqlfluff/pull/9049) [@bekoenig](https://github.com/bekoenig)
* ClickHouse: parse the INSERT ... FORMAT clause [#8941](https://github.com/sqlfluff/sqlfluff/pull/8941) [@adhavan18](https://github.com/adhavan18)
* fix(ci): keep the Windows temp dir outside the working tree [#9135](https://github.com/sqlfluff/sqlfluff/pull/9135) [@Duo-ee](https://github.com/Duo-ee)
* Rust parser: align BigQuery recovery at mixed terminators [#9118](https://github.com/sqlfluff/sqlfluff/pull/9118) [@hector2394](https://github.com/hector2394)
* docs: Document the SQLMesh templater [#9121](https://github.com/sqlfluff/sqlfluff/pull/9121) [@alanmcruickshank](https://github.com/alanmcruickshank), Alan Cruickshank, [@WittierDinosaur](https://github.com/WittierDinosaur), [@cubic-dev-ai[bot]](https://github.com/apps/cubic-dev-ai)
* fix(core): report invalid large-file skip limits as user errors [#9070](https://github.com/sqlfluff/sqlfluff/pull/9070) [@lss680455-create](https://github.com/lss680455-create)
* Add dbt YAML conversion helpers to the Jinja templater [#9010](https://github.com/sqlfluff/sqlfluff/pull/9010) [@ManeeGit](https://github.com/ManeeGit)
* perf(parser): skip the Rust arena tree when Rust rules are off [#9036](https://github.com/sqlfluff/sqlfluff/pull/9036) [@joshmarkovic](https://github.com/joshmarkovic)
* Postgres: parse more than one action in ALTER FUNCTION and ALTER PROCEDURE [#9124](https://github.com/sqlfluff/sqlfluff/pull/9124) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* fix(config): report invalid INI config as a user error [#9068](https://github.com/sqlfluff/sqlfluff/pull/9068) [@lss680455-create](https://github.com/lss680455-create)
* BigQuery: Support DISTINCT and WITH pipe operators [#9112](https://github.com/sqlfluff/sqlfluff/pull/9112) [@ananya-patel81](https://github.com/ananya-patel81), [@claude](https://github.com/claude)
* fix(rust): stop AnyNumberOf at a terminator like Python's longest_match [#9111](https://github.com/sqlfluff/sqlfluff/pull/9111) [@keraion](https://github.com/keraion)
* ANSI: Fix DropModelStatementSegment type name (drop_model_statement) [#9113](https://github.com/sqlfluff/sqlfluff/pull/9113) [@ananya-patel81](https://github.com/ananya-patel81), [@claude](https://github.com/claude)
* fix(cli): keep --bench out of machine-readable lint output [#9098](https://github.com/sqlfluff/sqlfluff/pull/9098) [@Duo-ee](https://github.com/Duo-ee)
* fix(oracle): parse parenthesized ELSIF conditions [#9105](https://github.com/sqlfluff/sqlfluff/pull/9105) [@LinxuanLi-DS](https://github.com/LinxuanLi-DS)
* Postgres: parse ALTER and DROP FOREIGN DATA WRAPPER, and CREATE without HANDLER and VALIDATOR [#9093](https://github.com/sqlfluff/sqlfluff/pull/9093) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* fix(databricks): parse a materialized view COMMENT as a comment clause [#9109](https://github.com/sqlfluff/sqlfluff/pull/9109) [@Duo-ee](https://github.com/Duo-ee)
* Postgres: parse CREATE, ALTER and DROP RULE [#9099](https://github.com/sqlfluff/sqlfluff/pull/9099) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Postgres: parse CREATE, ALTER and DROP LANGUAGE [#9100](https://github.com/sqlfluff/sqlfluff/pull/9100) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* T-SQL: Support ALTER SCHEMA ... TRANSFER [#9114](https://github.com/sqlfluff/sqlfluff/pull/9114) [@ananya-patel81](https://github.com/ananya-patel81), [@claude](https://github.com/claude)
* Snowflake: parse VECTOR type parameters [#9117](https://github.com/sqlfluff/sqlfluff/pull/9117) [@landiinii](https://github.com/landiinii)
* build(deps): bump node-forge from 1.4.2 to 1.4.3 in /docsv [#9110](https://github.com/sqlfluff/sqlfluff/pull/9110) [@dependabot[bot]](https://github.com/apps/dependabot)
* chore: Sync Cargo.lock workspace versions to 4.5.0 [#9108](https://github.com/sqlfluff/sqlfluff/pull/9108) [@keraion](https://github.com/keraion)
* fix(ci): give flagged contributors a step they can actually take [#9107](https://github.com/sqlfluff/sqlfluff/pull/9107) [@Duo-ee](https://github.com/Duo-ee)
* docs: clarify rule group configuration [#9104](https://github.com/sqlfluff/sqlfluff/pull/9104) [@LinxuanLi-DS](https://github.com/LinxuanLi-DS)
* Postgres: parse SET TRANSACTION and SET SESSION CHARACTERISTICS [#9087](https://github.com/sqlfluff/sqlfluff/pull/9087) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Postgres: parse CREATE, ALTER and DROP EVENT TRIGGER [#9032](https://github.com/sqlfluff/sqlfluff/pull/9032) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Postgres: parse a DECLARE cursor query in more than one pair of brackets [#9086](https://github.com/sqlfluff/sqlfluff/pull/9086) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* build(deps): bump minimatch from 10.2.5 to 11.0.4 in /docsv [#9029](https://github.com/sqlfluff/sqlfluff/pull/9029) [@dependabot[bot]](https://github.com/apps/dependabot)
* Stop random SQLMesh segfault with a single gc.collect() call [#9075](https://github.com/sqlfluff/sqlfluff/pull/9075) [@rfanth](https://github.com/rfanth)
* fix(clickhouse): stop CP05 from recasing data type names [#9071](https://github.com/sqlfluff/sqlfluff/pull/9071) [@Cayan](https://github.com/Cayan)
* Fix rule code example and typo in configuration docs [#9052](https://github.com/sqlfluff/sqlfluff/pull/9052) [@rawsun007](https://github.com/rawsun007)
* fix(mysql): parse RESET PERSIST statements [#9065](https://github.com/sqlfluff/sqlfluff/pull/9065) [@mschoi0411](https://github.com/mschoi0411)
* perf(linter): skip the fix-mode post phase when nothing is left to fix [#9038](https://github.com/sqlfluff/sqlfluff/pull/9038) [@joshmarkovic](https://github.com/joshmarkovic)
* Postgres: parse SAVEPOINT, ROLLBACK TO, transaction modes and two-phase commit [#9018](https://github.com/sqlfluff/sqlfluff/pull/9018) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Postgres: parse the DECLARE, FETCH, MOVE and CLOSE cursor statements [#9031](https://github.com/sqlfluff/sqlfluff/pull/9031) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* perf(config): share each expanded dialect across configs [#9037](https://github.com/sqlfluff/sqlfluff/pull/9037) [@joshmarkovic](https://github.com/joshmarkovic)
* SQLite: parse SAVEPOINT, RELEASE and BEGIN transaction modes [#9043](https://github.com/sqlfluff/sqlfluff/pull/9043) [@chinmayajha](https://github.com/chinmayajha)
* SQLite: parse ==, ISNULL, NOTNULL and postfix NOT NULL [#9046](https://github.com/sqlfluff/sqlfluff/pull/9046) [@chinmayajha](https://github.com/chinmayajha)
* SQLite: parse [bracketed] identifiers [#9048](https://github.com/sqlfluff/sqlfluff/pull/9048) [@chinmayajha](https://github.com/chinmayajha)
* SQLite: parse INDEXED BY and NOT INDEXED [#9047](https://github.com/sqlfluff/sqlfluff/pull/9047) [@chinmayajha](https://github.com/chinmayajha)
* feat(mysql): support SET ROLE statements (#9056) [#9059](https://github.com/sqlfluff/sqlfluff/pull/9059) [@Pyhroff](https://github.com/Pyhroff)
* fix(postgres): parse CHECKPOINT statements [#9028](https://github.com/sqlfluff/sqlfluff/pull/9028) [@Muneer320](https://github.com/Muneer320)
* SQLite: parse COLLATE in expressions [#9044](https://github.com/sqlfluff/sqlfluff/pull/9044) [@chinmayajha](https://github.com/chinmayajha)
* MySQL: parse full-text MATCH ... AGAINST search [#8991](https://github.com/sqlfluff/sqlfluff/pull/8991) [@adhavan18](https://github.com/adhavan18)
* Databricks: support the ALTER statement family [#8860](https://github.com/sqlfluff/sqlfluff/pull/8860) [@taslater](https://github.com/taslater), [@claude](https://github.com/claude)
* Fix Snowflake parsing of tables named CHANGES [#9051](https://github.com/sqlfluff/sqlfluff/pull/9051) [@jakadam2](https://github.com/jakadam2)
* Publish SQLMesh templater to PyPI with Trusted Publishing [#9063](https://github.com/sqlfluff/sqlfluff/pull/9063) [@alanmcruickshank](https://github.com/alanmcruickshank)
* ci(rust): run the sqlfluffrs integration tests and add a tox test-rs env [#9050](https://github.com/sqlfluff/sqlfluff/pull/9050) [@keraion](https://github.com/keraion)
* SQLite: allow the remaining fallback keywords as identifiers [#9045](https://github.com/sqlfluff/sqlfluff/pull/9045) [@chinmayajha](https://github.com/chinmayajha)
* feat(db2): support CREATE TABLE organization and storage clauses [#8920](https://github.com/sqlfluff/sqlfluff/pull/8920) [@bekoenig](https://github.com/bekoenig)
* fix(rust): match Python `PositionMarker` positions and newline offsets [#9007](https://github.com/sqlfluff/sqlfluff/pull/9007) [@keraion](https://github.com/keraion)
* feat(rust): experimental Rust engine orchestration and CLI [#8115](https://github.com/sqlfluff/sqlfluff/pull/8115) [@keraion](https://github.com/keraion)
* fix(parser): parse concatenation in simple CASE operands [#9020](https://github.com/sqlfluff/sqlfluff/pull/9020) [@hector2394](https://github.com/hector2394)
* fix(postgres): parse array STYPE in CREATE AGGREGATE [#9014](https://github.com/sqlfluff/sqlfluff/pull/9014) [@agustin18](https://github.com/agustin18)
* ClickHouse: parse projections without ORDER BY or GROUP BY [#9015](https://github.com/sqlfluff/sqlfluff/pull/9015) [@grobelr](https://github.com/grobelr), [@claude](https://github.com/claude)
* Snowflake: parse DCM ATTACH DATA METRIC FUNCTION statements [#9017](https://github.com/sqlfluff/sqlfluff/pull/9017) [@taweshaldev99](https://github.com/taweshaldev99)
* LT01: don't join two words when removing whitespace [#9008](https://github.com/sqlfluff/sqlfluff/pull/9008) [@Arsh624](https://github.com/Arsh624)
* fix(LT02): indent INSERT targets and VALUES rows one level [#8635](https://github.com/sqlfluff/sqlfluff/pull/8635) [@youssefadly237](https://github.com/youssefadly237)
* DuckDB: parse MERGE INTO with USING (cols), a bare UPDATE and INSERT BY NAME [#8997](https://github.com/sqlfluff/sqlfluff/pull/8997) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Postgres, DuckDB: parse * alongside other items in a RETURNING list [#9016](https://github.com/sqlfluff/sqlfluff/pull/9016) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Postgres: parse MERGE after a WITH clause and inside a CTE [#8999](https://github.com/sqlfluff/sqlfluff/pull/8999) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Snowflake: parse an empty PACKAGES list [#9009](https://github.com/sqlfluff/sqlfluff/pull/9009) [@badhope](https://github.com/badhope)
* Trino: parse FOR TIMESTAMP / VERSION AS OF time travel [#8990](https://github.com/sqlfluff/sqlfluff/pull/8990) [@adhavan18](https://github.com/adhavan18)
* DuckDB: parse the Parquet and JSON COPY TO options [#8989](https://github.com/sqlfluff/sqlfluff/pull/8989) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* fix(rust): count characters, not bytes, in infer_next_position [#8996](https://github.com/sqlfluff/sqlfluff/pull/8996) [@keraion](https://github.com/keraion)
* fix(tsql): make TQ02's fix converge on multi-procedure files [#8988](https://github.com/sqlfluff/sqlfluff/pull/8988) [@keraion](https://github.com/keraion)
* fix(rust): build 2-arg FFI slices and stop truncating parser aux blocks [#8998](https://github.com/sqlfluff/sqlfluff/pull/8998) [@keraion](https://github.com/keraion)
* fix(starrocks): use CommaSegment for fixed range partition grammar (#8897) [#8899](https://github.com/sqlfluff/sqlfluff/pull/8899) [@Pyhroff](https://github.com/Pyhroff)
* DuckDB: parse EXPORT DATABASE and IMPORT DATABASE [#8966](https://github.com/sqlfluff/sqlfluff/pull/8966) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* chore: Replace once_cell with std::sync::LazyLock [#8987](https://github.com/sqlfluff/sqlfluff/pull/8987) [@keraion](https://github.com/keraion)
* chore: Remove unused bincode pickle hooks from Rust file-slice classes [#8986](https://github.com/sqlfluff/sqlfluff/pull/8986) [@keraion](https://github.com/keraion)
* DuckDB: parse SUMMARIZE, and DESCRIBE/SHOW/SUMMARIZE as subqueries [#8982](https://github.com/sqlfluff/sqlfluff/pull/8982) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Hive: Support `WITH ROLLUP` and `WITH CUBE` in `GROUP BY` [#8974](https://github.com/sqlfluff/sqlfluff/pull/8974) [@lee3Q](https://github.com/lee3Q)
* DuckDB: parse the remaining generic COPY TO options [#8981](https://github.com/sqlfluff/sqlfluff/pull/8981) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* CP02: Check the literal part of partly templated identifiers [#8947](https://github.com/sqlfluff/sqlfluff/pull/8947) [@555aaditya](https://github.com/555aaditya)
* Preserve identifier meaning when RF06 removes quotes [#8949](https://github.com/sqlfluff/sqlfluff/pull/8949) [@Jackmeson1](https://github.com/Jackmeson1), [@claude](https://github.com/claude)
* DuckDB: parse USING KEY in recursive CTEs [#8964](https://github.com/sqlfluff/sqlfluff/pull/8964) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* DuckDB: parse COPY FROM DATABASE [#8976](https://github.com/sqlfluff/sqlfluff/pull/8976) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Snowflake: Support SHOW for tags, governance policies, DMFs and network rules [#8978](https://github.com/sqlfluff/sqlfluff/pull/8978) [@sai-sakalam](https://github.com/sai-sakalam)
* Fix multi-process hang when the Rust parser panics [#8969](https://github.com/sqlfluff/sqlfluff/pull/8969) [@shi-vy](https://github.com/shi-vy), [@claude](https://github.com/claude), Shivy
* Postgres: allow ONLY before ATTACH/DETACH PARTITION with qualified partition names [#8973](https://github.com/sqlfluff/sqlfluff/pull/8973) [@DOs0x12](https://github.com/DOs0x12), Dmitry Osetrov
* Postgres: support JSON_TABLE (PostgreSQL 17) [#8972](https://github.com/sqlfluff/sqlfluff/pull/8972) [@sameer-malve](https://github.com/sameer-malve), [@claude](https://github.com/claude)
* build(deps): bump follow-redirects from 1.16.1 to 1.16.2 in /docsv [#8954](https://github.com/sqlfluff/sqlfluff/pull/8954) [@dependabot[bot]](https://github.com/apps/dependabot)
* build(deps): bump node-forge from 1.4.0 to 1.4.2 in /docsv [#8955](https://github.com/sqlfluff/sqlfluff/pull/8955) [@dependabot[bot]](https://github.com/apps/dependabot)
* Postgres, Greenplum: parse IS [NOT] DISTINCT FROM in the SELECT clause [#8962](https://github.com/sqlfluff/sqlfluff/pull/8962) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* Prevent LT14 exceptions on newlines inserted by an earlier fix [#8959](https://github.com/sqlfluff/sqlfluff/pull/8959) [@Jackmeson1](https://github.com/Jackmeson1), [@claude](https://github.com/claude)
* Parse a window frame clause that isn't preceded by ORDER BY [#8963](https://github.com/sqlfluff/sqlfluff/pull/8963) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* DuckDB: parse PRAGMA statements [#8965](https://github.com/sqlfluff/sqlfluff/pull/8965) [@vidigoat](https://github.com/vidigoat), [@claude](https://github.com/claude)
* build(deps): bump the github-actions group with 3 updates [#8960](https://github.com/sqlfluff/sqlfluff/pull/8960) [@dependabot[bot]](https://github.com/apps/dependabot)
* Parser: treat a closing bracket as a code boundary for keyword terminators [#8543](https://github.com/sqlfluff/sqlfluff/pull/8543) [@taslater](https://github.com/taslater), [@claude](https://github.com/claude)
* build(deps): bump rustls from 0.23.45 to 0.23.46 in /sqlfluffrs [#8946](https://github.com/sqlfluff/sqlfluff/pull/8946) [@dependabot[bot]](https://github.com/apps/dependabot)

## New Contributors

* [@sameer-malve](https://github.com/sameer-malve) made their first contribution in [#8972](https://github.com/sqlfluff/sqlfluff/pull/8972)
* [@DOs0x12](https://github.com/DOs0x12) made their first contribution in [#8973](https://github.com/sqlfluff/sqlfluff/pull/8973)
* [@lee3Q](https://github.com/lee3Q) made their first contribution in [#8974](https://github.com/sqlfluff/sqlfluff/pull/8974)
* [@badhope](https://github.com/badhope) made their first contribution in [#9009](https://github.com/sqlfluff/sqlfluff/pull/9009)
* [@youssefadly237](https://github.com/youssefadly237) made their first contribution in [#8635](https://github.com/sqlfluff/sqlfluff/pull/8635)
* [@Arsh624](https://github.com/Arsh624) made their first contribution in [#9008](https://github.com/sqlfluff/sqlfluff/pull/9008)
* [@taweshaldev99](https://github.com/taweshaldev99) made their first contribution in [#9017](https://github.com/sqlfluff/sqlfluff/pull/9017)
* [@grobelr](https://github.com/grobelr) made their first contribution in [#9015](https://github.com/sqlfluff/sqlfluff/pull/9015)
* [@agustin18](https://github.com/agustin18) made their first contribution in [#9014](https://github.com/sqlfluff/sqlfluff/pull/9014)
* [@chinmayajha](https://github.com/chinmayajha) made their first contribution in [#9045](https://github.com/sqlfluff/sqlfluff/pull/9045)
* [@Muneer320](https://github.com/Muneer320) made their first contribution in [#9028](https://github.com/sqlfluff/sqlfluff/pull/9028)
* [@mschoi0411](https://github.com/mschoi0411) made their first contribution in [#9065](https://github.com/sqlfluff/sqlfluff/pull/9065)
* [@LinxuanLi-DS](https://github.com/LinxuanLi-DS) made their first contribution in [#9104](https://github.com/sqlfluff/sqlfluff/pull/9104)
* [@landiinii](https://github.com/landiinii) made their first contribution in [#9117](https://github.com/sqlfluff/sqlfluff/pull/9117)
* [@ananya-patel81](https://github.com/ananya-patel81) made their first contribution in [#9114](https://github.com/sqlfluff/sqlfluff/pull/9114)
* [@lss680455-create](https://github.com/lss680455-create) made their first contribution in [#9068](https://github.com/sqlfluff/sqlfluff/pull/9068)
* [@ManeeGit](https://github.com/ManeeGit) made their first contribution in [#9010](https://github.com/sqlfluff/sqlfluff/pull/9010)
* [@vladosskins178](https://github.com/vladosskins178) made their first contribution in [#9080](https://github.com/sqlfluff/sqlfluff/pull/9080)
* [@Rajatendu1](https://github.com/Rajatendu1) made their first contribution in [#9140](https://github.com/sqlfluff/sqlfluff/pull/9140)
* [@chaitanyachaudhary30](https://github.com/chaitanyachaudhary30) made their first contribution in [#9145](https://github.com/sqlfluff/sqlfluff/pull/9145)
* [@iyuzhang](https://github.com/iyuzhang) made their first contribution in [#9153](https://github.com/sqlfluff/sqlfluff/pull/9153)
* [@sxwangsxwang1](https://github.com/sxwangsxwang1) made their first contribution in [#9150](https://github.com/sqlfluff/sqlfluff/pull/9150)
* [@NielsZeilemaker](https://github.com/NielsZeilemaker) made their first contribution in [#9119](https://github.com/sqlfluff/sqlfluff/pull/9119)
* [@d-daemon](https://github.com/d-daemon) made their first contribution in [#9159](https://github.com/sqlfluff/sqlfluff/pull/9159)
* [@PantelisTsagkas](https://github.com/PantelisTsagkas) made their first contribution in [#9158](https://github.com/sqlfluff/sqlfluff/pull/9158)
* [@LuciferAksh](https://github.com/LuciferAksh) made their first contribution in [#9155](https://github.com/sqlfluff/sqlfluff/pull/9155)
* [@kavyalavti](https://github.com/kavyalavti) made their first contribution in [#9163](https://github.com/sqlfluff/sqlfluff/pull/9163)
* [@sanidhyasaluja](https://github.com/sanidhyasaluja) made their first contribution in [#9157](https://github.com/sqlfluff/sqlfluff/pull/9157)
* [@aaryagodbole](https://github.com/aaryagodbole) made their first contribution in [#9081](https://github.com/sqlfluff/sqlfluff/pull/9081)
* [@Daniel-Kav](https://github.com/Daniel-Kav) made their first contribution in [#9178](https://github.com/sqlfluff/sqlfluff/pull/9178)
* [@v3ravani](https://github.com/v3ravani) made their first contribution in [#9085](https://github.com/sqlfluff/sqlfluff/pull/9085)
* [@Shah-Aayush](https://github.com/Shah-Aayush) made their first contribution in [#8968](https://github.com/sqlfluff/sqlfluff/pull/8968)
* [@harshalpawar2810](https://github.com/harshalpawar2810) made their first contribution in [#9196](https://github.com/sqlfluff/sqlfluff/pull/9196)
* [@ARAYN7011](https://github.com/ARAYN7011) made their first contribution in [#9164](https://github.com/sqlfluff/sqlfluff/pull/9164)
* [@YK-03](https://github.com/YK-03) made their first contribution in [#9212](https://github.com/sqlfluff/sqlfluff/pull/9212)
* [@gedaliakliger](https://github.com/gedaliakliger) made their first contribution in [#9215](https://github.com/sqlfluff/sqlfluff/pull/9215)
* [@rehqureshi](https://github.com/rehqureshi) made their first contribution in [#9222](https://github.com/sqlfluff/sqlfluff/pull/9222)
* [@yash-yeole](https://github.com/yash-yeole) made their first contribution in [#9223](https://github.com/sqlfluff/sqlfluff/pull/9223)
* [@AzalHoseinian](https://github.com/AzalHoseinian) made their first contribution in [#9227](https://github.com/sqlfluff/sqlfluff/pull/9227)
* [@milonithakkar](https://github.com/milonithakkar) made their first contribution in [#9220](https://github.com/sqlfluff/sqlfluff/pull/9220)
* [@Avavaziri](https://github.com/Avavaziri) made their first contribution in [#9237](https://github.com/sqlfluff/sqlfluff/pull/9237)
* [@bnspopi](https://github.com/bnspopi) made their first contribution in [#9262](https://github.com/sqlfluff/sqlfluff/pull/9262)
* [@RogueTex](https://github.com/RogueTex) made their first contribution in [#9274](https://github.com/sqlfluff/sqlfluff/pull/9274)
* [@suseesuresh2007](https://github.com/suseesuresh2007) made their first contribution in [#9270](https://github.com/sqlfluff/sqlfluff/pull/9270)
* [@Sam-Razavi](https://github.com/Sam-Razavi) made their first contribution in [#9253](https://github.com/sqlfluff/sqlfluff/pull/9253)
* [@nilay-v3rma](https://github.com/nilay-v3rma) made their first contribution in [#9247](https://github.com/sqlfluff/sqlfluff/pull/9247)
* [@Pratik-3706](https://github.com/Pratik-3706) made their first contribution in [#9259](https://github.com/sqlfluff/sqlfluff/pull/9259)
* [@InnoxCodes](https://github.com/InnoxCodes) made their first contribution in [#9241](https://github.com/sqlfluff/sqlfluff/pull/9241)
* [@Raed2180416](https://github.com/Raed2180416) made their first contribution in [#9231](https://github.com/sqlfluff/sqlfluff/pull/9231)
* [@SAMARTHJAISWAL](https://github.com/SAMARTHJAISWAL) made their first contribution in [#9139](https://github.com/sqlfluff/sqlfluff/pull/9139)
* [@ethan3011](https://github.com/ethan3011) made their first contribution in [#9310](https://github.com/sqlfluff/sqlfluff/pull/9310)
* [@Cyber-Marty](https://github.com/Cyber-Marty) made their first contribution in [#9288](https://github.com/sqlfluff/sqlfluff/pull/9288)
* [@marinafrank](https://github.com/marinafrank) made their first contribution in [#9251](https://github.com/sqlfluff/sqlfluff/pull/9251)
* [@Ho3pLi](https://github.com/Ho3pLi) made their first contribution in [#9322](https://github.com/sqlfluff/sqlfluff/pull/9322)
* [@m86hussein](https://github.com/m86hussein) made their first contribution in [#9289](https://github.com/sqlfluff/sqlfluff/pull/9289)
* [@gathre](https://github.com/gathre) made their first contribution in [#9335](https://github.com/sqlfluff/sqlfluff/pull/9335)
* [@anuragb-gif](https://github.com/anuragb-gif) made their first contribution in [#9360](https://github.com/sqlfluff/sqlfluff/pull/9360)
* [@Arunarajeswarikk](https://github.com/Arunarajeswarikk) made their first contribution in [#9373](https://github.com/sqlfluff/sqlfluff/pull/9373)
* [@tm-333](https://github.com/tm-333) made their first contribution in [#9376](https://github.com/sqlfluff/sqlfluff/pull/9376)

## [4.5.0] - 2026-10-30

## Highlights

This minor release focuses on performance, clearer diagnostics and new layout options, alongside a large wave of Databricks and SparkSQL support and a broad set of dialect improvements and bug fixes.

* **Linting is faster across the board.** A series of performance changes removes quadratic work in the layout rules and `LT09`, reuses whole-file reflow sequences across rules, and skips parse subtrees that can't match. It also cuts fixed costs every linted file pays and sends less data to and from worker processes. The Rust engine also gets lower allocation overhead and a per-process regex cache.
* **Parse errors are easier to act on.** Unparsable-section messages now name the unexpected token and show the grammar the parser expected. Diagnostics on templated code now carry full source positions.
* **New layout and convention options.**
  * `LT05` gains a `list_wrapping = fill` option that puts as many list elements on each line as fit, rather than one per line.
  * The new `indented_using_on_newline` option indents `ON`/`USING` below a join target on its own line.
  * `CV03` adds a `require_multiline_forbid_single_line` trailing-comma policy.
  * `fixed_suffix` can now be set in config, not just on the CLI.
* **Databricks and SparkSQL support grows a lot**, including:
  * SQL scripting and stored procedures
  * Unity Catalog `SHOW`/`DESCRIBE`, privileges and tags
  * `GEOGRAPHY`/`GEOMETRY` types
  * `EXECUTE IMMEDIATE` and named parameter markers
  * SQL-bodied `CREATE FUNCTION`
  * a Databricks parameter style for the placeholder templater
* **The Jinja templater supports more dbt behaviour.** It adds dbt materialization blocks and the `fromjson`/`tojson` helpers, and fixes `return` handling in nested macros defined in the same file.

Beyond that, this release expands parsing support across DuckDB, Snowflake, T-SQL, MySQL/MariaDB, PostgreSQL, ClickHouse, SQLite, Trino, Oracle, Redshift, BigQuery, Flink, Db2, StarRocks, Doris and other dialects. Rule fixes stop several autofixes from changing query meaning: `ST02`, `ST06`, `ST08`, `ST09` and `CV06` now preserve precedence, parentheses, operators and statement boundaries. Other fixes reduce false positives in `AL05`, `AM01`, `AM07`, `RF01`, `RF03` and `LT09`. SQLFluff also now supports Click 8.5.

This release also includes first-time contributions from **fifty-five** new contributors. Thank you all for your contributions. 🏆

## What’s Changed

* Trino: parse CREATE/DROP MATERIALIZED VIEW [#8940](https://github.com/sqlfluff/sqlfluff/pull/8940) [@adhavan18](https://github.com/adhavan18)
* Fix LT02 blank-line growth after empty inline templates [#8944](https://github.com/sqlfluff/sqlfluff/pull/8944) [@zhangxinyao88](https://github.com/zhangxinyao88)
* SparkSQL: Support multi-column TABLE() arguments (#8761) @WittierDinosaur, @claude
* T-SQL: Parse $PARTITION.<function>() calls [#8917](https://github.com/sqlfluff/sqlfluff/pull/8917) [@pujitha24](https://github.com/pujitha24)
* Snowflake: Support aggregation and projection policies [#8936](https://github.com/sqlfluff/sqlfluff/pull/8936) [@sai-sakalam](https://github.com/sai-sakalam)
* Postgres: support GROUP BY DISTINCT / ALL [#8925](https://github.com/sqlfluff/sqlfluff/pull/8925) [@YashG1836](https://github.com/YashG1836)
* Fix pre-commit end-of-file-fixer failure on main (vertica fixture) [#8929](https://github.com/sqlfluff/sqlfluff/pull/8929) [@YashG1836](https://github.com/YashG1836)
* Include source positions for templated diagnostics (#8697) @dheeraj-juvvadi, @claude
* linter: surface the expected grammar in unparsable messages (#8558) @taslater, @claude
* fix(RF03): only skip templated refs for the placeholder templater [#8561](https://github.com/sqlfluff/sqlfluff/pull/8561) [@udsy19](https://github.com/udsy19)
* Preserve expression precedence when ST02 negates a CASE (#8867) @Jackmeson1, @claude
* ClickHouse: Support multiple comma-separated actions in ALTER TABLE  [#8914](https://github.com/sqlfluff/sqlfluff/pull/8914) [@manjirisharma](https://github.com/manjirisharma)
* fix(vertica): support integer literals and DEFAULT in ALTER TABLE SET MERGEOUT [#8894](https://github.com/sqlfluff/sqlfluff/pull/8894) [@pranaysb](https://github.com/pranaysb)
* MySQL: support DESCRIBE, DESC and full EXPLAIN syntax [#8923](https://github.com/sqlfluff/sqlfluff/pull/8923) [@YashG1836](https://github.com/YashG1836)
* fix(doris): remove unsupported FlushStatementSegment from StatementSegment [#8901](https://github.com/sqlfluff/sqlfluff/pull/8901) [@Pyhroff](https://github.com/Pyhroff)
* fix(starrocks): remove unsupported FlushStatementSegment from StatementSegment [#8902](https://github.com/sqlfluff/sqlfluff/pull/8902) [@Pyhroff](https://github.com/Pyhroff)
* Fix pre-commit end-of-file-fixer failure on main [#8927](https://github.com/sqlfluff/sqlfluff/pull/8927) [@keraion](https://github.com/keraion)
* fix(doris): use CommaSegment for fixed range partition grammar [#8896](https://github.com/sqlfluff/sqlfluff/pull/8896) [@pranaysb](https://github.com/pranaysb)
* Test rule-filter options in the diff-quality integration [#8898](https://github.com/sqlfluff/sqlfluff/pull/8898) [@zhangxinyao88](https://github.com/zhangxinyao88)
* fix(LT09): do not rejoin single select target when line length exceeds limit (#8624) [#8863](https://github.com/sqlfluff/sqlfluff/pull/8863) [@askarshabdanov1-collab](https://github.com/askarshabdanov1-collab)
* SQLite: allow MATCH, VIRTUAL and LAST as identifiers [#8905](https://github.com/sqlfluff/sqlfluff/pull/8905) [@kennywu411-dev](https://github.com/kennywu411-dev)
* perf: skip subtrees that cannot match and trim redundant rule work [#8910](https://github.com/sqlfluff/sqlfluff/pull/8910) [@joshmarkovic](https://github.com/joshmarkovic)
* fix(postgres): resolve COLUMN keyword ref in AlterForeignTableActionSegment [#8888](https://github.com/sqlfluff/sqlfluff/pull/8888) [@pranaysb](https://github.com/pranaysb)
* Add show statement to MySQL [#8812](https://github.com/sqlfluff/sqlfluff/pull/8812) [@bigbuger](https://github.com/bigbuger)
* fix(mysql, mariadb): resolve TableReference typo and optional validation in ALTER TABLE EXCHANGE PARTITION [#8878](https://github.com/sqlfluff/sqlfluff/pull/8878) [@askarshabdanov1-collab](https://github.com/askarshabdanov1-collab)
* fix(db2): register INVALID keyword for XML index definitions [#8892](https://github.com/sqlfluff/sqlfluff/pull/8892) [@pranaysb](https://github.com/pranaysb)
* fix(redshift): replace postgres-only statements with Redshift grammar (#8856) @Duo-ee, adenyoung
* fix(trino): support CREATE FUNCTION with RETURN and register missing keywords [#8881](https://github.com/sqlfluff/sqlfluff/pull/8881) [@askarshabdanov1-collab](https://github.com/askarshabdanov1-collab)
* fix(flink): add missing BUCKETS and BUCKET unreserved keywords [#8879](https://github.com/sqlfluff/sqlfluff/pull/8879) [@askarshabdanov1-collab](https://github.com/askarshabdanov1-collab)
* T-SQL: Fix RuntimeError from keywords missing in the dialect [#8872](https://github.com/sqlfluff/sqlfluff/pull/8872) [@555aaditya](https://github.com/555aaditya)
* Databricks: support Unity Catalog SHOW, DESCRIBE, privileges and tags (#8862) @taslater, @claude
* fix(databricks): register NOVALIDATE keyword and support constraint option [#8890](https://github.com/sqlfluff/sqlfluff/pull/8890) [@pranaysb](https://github.com/pranaysb)
* feat(db2): support all COMMENT ON object types [#8908](https://github.com/sqlfluff/sqlfluff/pull/8908) [@bekoenig](https://github.com/bekoenig)
* feat(flink): support common Flink 1.20 SQL constructs [#8912](https://github.com/sqlfluff/sqlfluff/pull/8912) [@kalanyuz](https://github.com/kalanyuz)
* RF02: list ignore_words and ignore_words_regex in config_keywords [#8907](https://github.com/sqlfluff/sqlfluff/pull/8907) [@rawsun007](https://github.com/rawsun007)
* Clarify CV06 diagnostics for misplaced semicolons [#8911](https://github.com/sqlfluff/sqlfluff/pull/8911) [@sugarzzzcccsss](https://github.com/sugarzzzcccsss)
* perf(core): cut three fixed costs that every linted file pays [#8909](https://github.com/sqlfluff/sqlfluff/pull/8909) [@joshmarkovic](https://github.com/joshmarkovic)
* AM01: Don't flag DISTINCT ON used with GROUP BY [#8919](https://github.com/sqlfluff/sqlfluff/pull/8919) [@555aaditya](https://github.com/555aaditya)
* Add indented_using_on_newline to indent ON/USING below a join target on its own line (#8864) @pjpscriv, [@cubic-dev-ai[bot]](https://github.com/apps/cubic-dev-ai)
* Snowflake: Support data metric functions on tables and views [#8885](https://github.com/sqlfluff/sqlfluff/pull/8885) [@sai-sakalam](https://github.com/sai-sakalam)
* SQLite: stop parsing bare functions and literals as column references [#8903](https://github.com/sqlfluff/sqlfluff/pull/8903) [@kennywu411-dev](https://github.com/kennywu411-dev)
* Bracketed: drop the redundant trailing gap match (#8848) @WittierDinosaur, @claude, Danny Jones
* fix(sqlite): add PARTIAL and SIMPLE unreserved keywords for foreign key MATCH clause [#8880](https://github.com/sqlfluff/sqlfluff/pull/8880) [@askarshabdanov1-collab](https://github.com/askarshabdanov1-collab)
* T-SQL: Accept signed values and bare CACHE in CREATE SEQUENCE [#8875](https://github.com/sqlfluff/sqlfluff/pull/8875) [@555aaditya](https://github.com/555aaditya)
* SparkSQL: Support named parameter markers (#8765) @WittierDinosaur, @claude
* perf(reflow): find alignment siblings in a single walk (#8869) @Duo-ee, adenyoung
* T-SQL: Support ENABLE TRIGGER statement [#8865](https://github.com/sqlfluff/sqlfluff/pull/8865) [@555aaditya](https://github.com/555aaditya)
* fix(redshift): parse SHOW statements (#8857) @Duo-ee, adenyoung
* fix(trino): parse TRUNCATE TABLE statements (#8858) @Duo-ee, adenyoung
* Add dbt JSON conversion helpers to the Jinja templater [#8853](https://github.com/sqlfluff/sqlfluff/pull/8853) [@hector2394](https://github.com/hector2394)
* fix(clickhouse): preserve case-sensitive function names [#8852](https://github.com/sqlfluff/sqlfluff/pull/8852) [@hector2394](https://github.com/hector2394)
* Databricks: support SQL scripting and stored procedures (#8847) @taslater, @claude
* SparkSQL/Databricks: accept keywords used as identifiers, JSON path wildcards and bracketed set operands (#8846) @taslater, @claude
* Databricks: support GEOGRAPHY and GEOMETRY types (#8851) @taslater, @claude
* fix(bigquery): parse date parts by argument position [#8703](https://github.com/sqlfluff/sqlfluff/pull/8703) [@normaltank](https://github.com/normaltank)
* fix: support Click 8.5.0 (#8648) @Sameera-14, @WittierDinosaur
* CV06: preserve line-comment boundaries when moving newline semicolons [#8819](https://github.com/sqlfluff/sqlfluff/pull/8819) [@sunxiuguo](https://github.com/sunxiuguo)
* fix(snowflake): support DCM stream, procedure and task definitions [#8838](https://github.com/sqlfluff/sqlfluff/pull/8838) [@hector2394](https://github.com/hector2394)
* fix(jinja): support dbt materialization blocks in the Jinja templater [#8704](https://github.com/sqlfluff/sqlfluff/pull/8704) [@ozenyunus35](https://github.com/ozenyunus35)
* Fix line-range noqa directive matching with disable_noqa_except (#8834) [#8837](https://github.com/sqlfluff/sqlfluff/pull/8837) [@manjirisharma](https://github.com/manjirisharma)
* Placeholder templater: add a Databricks parameter style (#8544) @taslater, @claude
* Databricks: support SHOW GRANTS (#8516) @taslater, @claude
* Databricks: parse inline FLOW clauses on streaming tables (#8520) @taslater, @claude
* parser: name the unexpected token in leftover unparsable messages [#8559](https://github.com/sqlfluff/sqlfluff/pull/8559) [@taslater](https://github.com/taslater)
* Databricks: allow %-prefixed body lines in a magic cell (#8545) @taslater, @claude
* Postgres: Support CREATE, ALTER and DROP TABLESPACE [#8830](https://github.com/sqlfluff/sqlfluff/pull/8830) [@ozenyunus35](https://github.com/ozenyunus35)
* Enable fixed_suffix in config [#8796](https://github.com/sqlfluff/sqlfluff/pull/8796) [@victorwon2001](https://github.com/victorwon2001)
* Snowflake: allow indentation for CREATE and ALTER FILE FORMAT [#8641](https://github.com/sqlfluff/sqlfluff/pull/8641) [@ryanakml](https://github.com/ryanakml)
* Fix table-name extraction in the basic API example [#8774](https://github.com/sqlfluff/sqlfluff/pull/8774) [@Insecshin](https://github.com/Insecshin)
* Keep following statements executable when CV06 moves a semicolon (#8811) @Jackmeson1, @claude
* Drop trailing commas before FROM in CV02, AL06 and AL07 doc examples [#8842](https://github.com/sqlfluff/sqlfluff/pull/8842) [@rawsun007](https://github.com/rawsun007)
* Fix silent miss on repeated CTE wildcards in set expressions (AM07) (#8542) (#8827) @XTZDevTEch, Tobias Richter
* fix(mysql): add lexer support for DELIMITER and SOURCE, plus related fixes in Rust and Python (#8797) @rfanth, @claude
* Preserve select order for positional column bindings in ST06 (#8795) @Jackmeson1, @claude
* fix(RF01): allow ClickHouse JSON, Tuple and Nested dot access [#8805](https://github.com/sqlfluff/sqlfluff/pull/8805) [@Cayan](https://github.com/Cayan)
* Redshift: support dynamic data masking policies [#8818](https://github.com/sqlfluff/sqlfluff/pull/8818) [@Duo-ee](https://github.com/Duo-ee)
* Databricks: preserve magic-cell newlines for LT01 [#8841](https://github.com/sqlfluff/sqlfluff/pull/8841) [@Duo-ee](https://github.com/Duo-ee)
* Support underscores in SQLite numeric literals [#8844](https://github.com/sqlfluff/sqlfluff/pull/8844) [@yagruda](https://github.com/yagruda)
* DuckDB: parse multi-file COPY TO options [#8826](https://github.com/sqlfluff/sqlfluff/pull/8826) [@student-shivamm](https://github.com/student-shivamm)
* build(deps): bump source-map-js from 1.2.1 to 1.2.2 in /docsv (#8845) [@dependabot[bot]](https://github.com/apps/dependabot)
* perf: reuse whole-file reflow sequences and speed up type checks [#8804](https://github.com/sqlfluff/sqlfluff/pull/8804) [@joshmarkovic](https://github.com/joshmarkovic)
* build(deps): bump follow-redirects from 1.16.0 to 1.16.1 in /docsv (#8806) [@dependabot[bot]](https://github.com/apps/dependabot)
* Snowflake: Support GIT REPOSITORY statements [#8803](https://github.com/sqlfluff/sqlfluff/pull/8803) [@sai-sakalam](https://github.com/sai-sakalam)
* docs: clarify error-category ignore configuration [#8807](https://github.com/sqlfluff/sqlfluff/pull/8807) [@dsilvadeepal](https://github.com/dsilvadeepal)
* Postgres: Support ALTER COLUMN SET EXPRESSION AS (#8705) (#8809) Elena Rostova
* T-SQL: Support HASH indexes and BUCKET_COUNT on memory-optimized tables (#8737) [#8786](https://github.com/sqlfluff/sqlfluff/pull/8786) [@TerraEnginner-dev](https://github.com/TerraEnginner-dev)
* SparkSQL: Support CREATE FUNCTION with a SQL body (#8764) @WittierDinosaur, @claude
* T-SQL: Support $action inside expressions in MERGE OUTPUT clause (#8739) [#8748](https://github.com/sqlfluff/sqlfluff/pull/8748) [@paneendrakumar0](https://github.com/paneendrakumar0)
* BigQuery: parse WITH expressions (#8620) @devYRPauli, @claude
* Keep aliases used in WINDOW and other SELECT clauses (AL05) (#8793) @Jackmeson1, @claude
* fix(snowflake): parse date parts by function argument position [#8718](https://github.com/sqlfluff/sqlfluff/pull/8718) [@sunxiuguo](https://github.com/sunxiuguo)
* fix(snowflake): balance indentation for scripting CASE statement (#8690) [#8790](https://github.com/sqlfluff/sqlfluff/pull/8790) [@Dev-Engineer24](https://github.com/Dev-Engineer24)
* Snowflake: Support bind variables in CREATE/ALTER SECRET options (#8802) @michal-swiatowy, @claude
* T-SQL: Support empty OVER () clause for PERCENTILE_CONT and PERCENTILE_DISC (#8740) (#8788) @XTZDevTEch, Tobias Richter
* Fix dbt return handling in same-file nested Jinja macros [#8789](https://github.com/sqlfluff/sqlfluff/pull/8789) [@Uddoo](https://github.com/Uddoo)
* fix(RF04/RF05/CP02): scope column_aliases/table_aliases to the SELECT an alias belongs to [#8524](https://github.com/sqlfluff/sqlfluff/pull/8524) [@udsy19](https://github.com/udsy19)
* Postgres: reject col_name_keywords (e.g. BETWEEN) as bare data types (#6430) [#8588](https://github.com/sqlfluff/sqlfluff/pull/8588) [@mishra-prince](https://github.com/mishra-prince)
* fix(RF01): extend struct field resolution to six dialects [#8598](https://github.com/sqlfluff/sqlfluff/pull/8598) [@dennisimoo](https://github.com/dennisimoo)
* fix(mysql): stop silent misparses from the catch-all typed-literal rule (#8610) @rfanth, @claude
* fix(AL05): keep ClickHouse table function aliases in joins, comma lists [#8613](https://github.com/sqlfluff/sqlfluff/pull/8613) [@Cayan](https://github.com/Cayan)
* RF03: don't unqualify correlated references in APPLY / LATERAL subqueries (#8627) @FrankTub, @claude, Frank Tubbing
* T-SQL: parse GROUPING SETS, CUBE and ROLLUP in GROUP BY (#8738) [#8773](https://github.com/sqlfluff/sqlfluff/pull/8773) [@cyber-atharv](https://github.com/cyber-atharv)
* Keep the token text before a Jinja tag inside the token (#8615) @devYRPauli, @claude
* [MRG] Fix LT05 long ORDER BY lines ending with semicolons [#8687](https://github.com/sqlfluff/sqlfluff/pull/8687) [@itzzdev09](https://github.com/itzzdev09)
* Honor inline dialect directives when loading SQL files [#8664](https://github.com/sqlfluff/sqlfluff/pull/8664) [@Lingikaushikreddy](https://github.com/Lingikaushikreddy)
* Load the --stdin-filename config in render (#8779) @Jackmeson1, @claude
* Oracle: parse flashback query AS OF TIMESTAMP/SCN [#8699](https://github.com/sqlfluff/sqlfluff/pull/8699) [@adhavan18](https://github.com/adhavan18)
* ClickHouse: parse the query-level SAMPLE clause [#8696](https://github.com/sqlfluff/sqlfluff/pull/8696) [@adhavan18](https://github.com/adhavan18)
* DuckDB: Parse CREATE MACRO IF NOT EXISTS (#8695) @dheeraj-juvvadi, @claude
* SQLite: recognize hexadecimal literals with an uppercase 0X prefix [#8780](https://github.com/sqlfluff/sqlfluff/pull/8780) [@CLCK0622](https://github.com/CLCK0622)
* Trino: parse MATCH_RECOGNIZE row pattern matching [#8701](https://github.com/sqlfluff/sqlfluff/pull/8701) [@adhavan18](https://github.com/adhavan18)
* Postgres: support RETURNING WITH (OLD/NEW AS alias) (PostgreSQL 18) [#8719](https://github.com/sqlfluff/sqlfluff/pull/8719) [@reyhaan07](https://github.com/reyhaan07)
* DuckDB: parse DESCRIBE and the extra SHOW forms (#8711) @devanshranjan10, @claude
* DuckDB: parse GROUPING SETS, CUBE and ROLLUP in GROUP BY (#8702) @devanshranjan10, @claude
* MariaDB: parse RENAME COLUMN IF EXISTS [#8725](https://github.com/sqlfluff/sqlfluff/pull/8725) [@sovopr](https://github.com/sovopr)
* Keep subquery and row-constructor parentheses in ST08 fixes (#8745) @Jackmeson1, @claude
* LT01: don't glue a prefix operator onto another operator [#8768](https://github.com/sqlfluff/sqlfluff/pull/8768) [@pandasuwu](https://github.com/pandasuwu)
* SQLite: parse FTS5 UNINDEXED column declarations [#8772](https://github.com/sqlfluff/sqlfluff/pull/8772) [@CLCK0622](https://github.com/CLCK0622)
* Support LINENO statement in T-SQL dialect [#8775](https://github.com/sqlfluff/sqlfluff/pull/8775) [@yagruda](https://github.com/yagruda)
* perf(runner): send less data to and from worker processes [#8769](https://github.com/sqlfluff/sqlfluff/pull/8769) [@joshmarkovic](https://github.com/joshmarkovic)
* SparkSQL: Support qualified star among function arguments (#8760) @WittierDinosaur, @claude
* SparkSQL: Support chained LATERAL VIEW without AS (#8759) @WittierDinosaur, @claude
* SparkSQL: Allow PRIOR as an identifier (#8758) @WittierDinosaur, @claude
* fix(tsql): parse END CONVERSATION statements [#8755](https://github.com/sqlfluff/sqlfluff/pull/8755) [@oxura](https://github.com/oxura)
* perf(templater): compile each Jinja macro file once [#8763](https://github.com/sqlfluff/sqlfluff/pull/8763) [@joshmarkovic](https://github.com/joshmarkovic)
* Fix Rust escaping of StringLexer templates [#8753](https://github.com/sqlfluff/sqlfluff/pull/8753) [@yousefissa](https://github.com/yousefissa)
* StarRocks: Parse index types and properties [#8762](https://github.com/sqlfluff/sqlfluff/pull/8762) [@01zhas](https://github.com/01zhas)
* Snowflake: Support SECRET statements [#8754](https://github.com/sqlfluff/sqlfluff/pull/8754) [@sai-sakalam](https://github.com/sai-sakalam)
* perf: avoid quadratic work in layout rules [#8743](https://github.com/sqlfluff/sqlfluff/pull/8743) [@joshmarkovic](https://github.com/joshmarkovic)
* perf(reflow): speed up building reflow sequences [#8751](https://github.com/sqlfluff/sqlfluff/pull/8751) [@joshmarkovic](https://github.com/joshmarkovic)
* Postgres: support ENFORCED / NOT ENFORCED constraint attribute (#8694) @devanshranjan10, @claude
* Postgres: support ONLY in VACUUM and ANALYZE (#8712) @devanshranjan10, @claude
* Snowflake: fix ROW ACCESS POLICY parsing allow schema in FQN [#8574](https://github.com/sqlfluff/sqlfluff/pull/8574) [@fozcodes](https://github.com/fozcodes)
* docs: remove outdated Snowflake USING note from Rule ST07 [#8715](https://github.com/sqlfluff/sqlfluff/pull/8715) [@Shahzeb-DataEngineer](https://github.com/Shahzeb-DataEngineer)
* DuckDB: Parse CREATE OR REPLACE TYPE (#8698) @dheeraj-juvvadi, @claude
* Keep the null-safe equals operator when ST09 swaps operands (#8710) @Jackmeson1, @claude
* docs: Fix Gitlab image [#8717](https://github.com/sqlfluff/sqlfluff/pull/8717) [@sam-mosleh](https://github.com/sam-mosleh)
* fix(postgres): preserve spacing after VARIADIC (#8623) (#8661) @mikamikasuki, mac
* SparkSQL: Support GROUP BY ALL and keys as an alias (#8730) @WittierDinosaur, @claude
* LT09: Don't move meta segments out of the select clause (#8733) @WittierDinosaur, @claude
* Fix LT02 crash when implicit_indents = require collapses a line break (#8731) @WittierDinosaur, @claude
* perf(LT09): avoid quadratic search in wide select clauses [#8726](https://github.com/sqlfluff/sqlfluff/pull/8726) [@joshmarkovic](https://github.com/joshmarkovic)
* perf(rust): only probe `greedy_match` terminators where their hint hits [#8663](https://github.com/sqlfluff/sqlfluff/pull/8663) [@keraion](https://github.com/keraion)
* docs: Add notes for cubic that were noise or wrong [#8724](https://github.com/sqlfluff/sqlfluff/pull/8724) [@keraion](https://github.com/keraion)
* DuckDB: Parse list-comprehension position variables (#8676) @dheeraj-juvvadi, @claude
* feat(snowflake): Add Storage Lifecycle Policy DDL support [#8679](https://github.com/sqlfluff/sqlfluff/pull/8679) [@Abhidas747](https://github.com/Abhidas747)
* T-SQL: allow bare SYSTEM_VERSIONING = ON with no history-table options [#8700](https://github.com/sqlfluff/sqlfluff/pull/8700) [@adhavan18](https://github.com/adhavan18)
* Add an RF06 case for a case-sensitive quoted alias in Oracle [#8655](https://github.com/sqlfluff/sqlfluff/pull/8655) [@ColinHouse](https://github.com/ColinHouse)
* fix(mysql): Make FUNCTION/PROCEDURE parse and indent for MySQL/MariaDB declarations (#8692) @rfanth, @claude
* fix(mysql): parse CASE statements (#8689) @rfanth, @claude
* feat(clickhouse): add support for hypothetical projections [#8601](https://github.com/sqlfluff/sqlfluff/pull/8601) [@AndrewKurg](https://github.com/AndrewKurg)
* build(deps): bump rustls from 0.23.37 to 0.23.45 in /sqlfluffrs (#8684) [@dependabot[bot]](https://github.com/apps/dependabot)
* fix: Send diagnostics to stderr in the Rust parser [#8665](https://github.com/sqlfluff/sqlfluff/pull/8665) [@keraion](https://github.com/keraion)
* fix(mysql): indent procedural bodies, conditions and assignment lists (#8682) @rfanth, @claude
* DuckDB: Parse expressions in SET VARIABLE assignments [#8659](https://github.com/sqlfluff/sqlfluff/pull/8659) [@dheeraj-juvvadi](https://github.com/dheeraj-juvvadi)
* docs: link navbar logo to sqlfluff.com [#8683](https://github.com/sqlfluff/sqlfluff/pull/8683) [@alanmcruickshank](https://github.com/alanmcruickshank)
* DuckDB: Parse CSV export options in COPY TO [#8672](https://github.com/sqlfluff/sqlfluff/pull/8672) [@dheeraj-juvvadi](https://github.com/dheeraj-juvvadi)
* DuckDB: Parse CHECKPOINT statements (#8674) @dheeraj-juvvadi, @claude
* fix(mysql): parse BEGIN...END bodies as compound statements (#8531) @rfanth, @claude
* Databricks: restore LIVE and STREAMING LIVE view support (#8513) @taslater, @claude
* SparkSQL: support EXECUTE IMMEDIATE (#8515) @taslater, @claude
* SQLite: Parse multiple ON CONFLICT clauses in INSERT [#8658](https://github.com/sqlfluff/sqlfluff/pull/8658) [@dheeraj-juvvadi](https://github.com/dheeraj-juvvadi)
* SparkSQL/Databricks: accept NOT NULL and COLLATE on a struct field (#8522) @taslater, @claude
* Databricks: parse DROP MATERIALIZED VIEW [#8519](https://github.com/sqlfluff/sqlfluff/pull/8519) [@taslater](https://github.com/taslater)
* Add sparksql fixtures for CREATE TEMPORARY TABLE with a USING provider [#8656](https://github.com/sqlfluff/sqlfluff/pull/8656) [@ColinHouse](https://github.com/ColinHouse)
* DuckDB: Parse human-readable ROW_GROUP_SIZE_BYTES values [#8657](https://github.com/sqlfluff/sqlfluff/pull/8657) [@dheeraj-juvvadi](https://github.com/dheeraj-juvvadi)
* perf(rust): cut frame-engine allocation and copying [#8650](https://github.com/sqlfluff/sqlfluff/pull/8650) [@keraion](https://github.com/keraion)
* perf(rust): use a per-process regex cache [#8645](https://github.com/sqlfluff/sqlfluff/pull/8645) [@keraion](https://github.com/keraion)
* fix: check that verbose-debug  compiles [#8652](https://github.com/sqlfluff/sqlfluff/pull/8652) [@keraion](https://github.com/keraion)
* fix(LT09): preserve comments after SELECT modifiers [#8647](https://github.com/sqlfluff/sqlfluff/pull/8647) [@XerxesC-CN](https://github.com/XerxesC-CN)
* LT05: Do not move a trailing comment that contains a template tag (#8617) @devYRPauli, @claude
* Oracle: parse common SQL*Plus SET commands [#8577](https://github.com/sqlfluff/sqlfluff/pull/8577) [@MrDKOz](https://github.com/MrDKOz)
* build(deps): bump shell-quote from 1.8.3 to 1.12.0 in /docsv (#8644) [@dependabot[bot]](https://github.com/apps/dependabot)
* Snowflake: parse Cortex search service REFRESH [#8586](https://github.com/sqlfluff/sqlfluff/pull/8586) [@kovaacs](https://github.com/kovaacs)
* Oracle: support DELETE WHERE and INSERT ... WHERE in MERGE [#8541](https://github.com/sqlfluff/sqlfluff/pull/8541) [@adhavan18](https://github.com/adhavan18)
* feat(clickhouse): add support for replace table and for clone as [#8591](https://github.com/sqlfluff/sqlfluff/pull/8591) [@AndrewKurg](https://github.com/AndrewKurg)
* Postgres: accept PG 16-17 utility options and ON/OFF/0/1 option values (#8604) @devYRPauli, @claude
* docs: retire legacy Sphinx source after VitePress cutover [#8636](https://github.com/sqlfluff/sqlfluff/pull/8636) [@alanmcruickshank](https://github.com/alanmcruickshank)
* fix(CV07): guard one-sided liftable-whitespace fix independently [#8521](https://github.com/sqlfluff/sqlfluff/pull/8521) [@udsy19](https://github.com/udsy19)
* Add multiline-aware CV03 trailing comma policy [#8473](https://github.com/sqlfluff/sqlfluff/pull/8473) [@nickita-khylkouski](https://github.com/nickita-khylkouski)
* fix(dialect): allow column reference in redshift's exclude syntax [#8633](https://github.com/sqlfluff/sqlfluff/pull/8633) [@luqmansen](https://github.com/luqmansen)
* LT05: add a list_wrapping option to fill long lists (#8580) @devYRPauli, @claude
* RF06: Preserve MySQL and MariaDB account quotes [#8638](https://github.com/sqlfluff/sqlfluff/pull/8638) [@yuefdev](https://github.com/yuefdev)
* fix(mysql): parse KILL statements (#8584) @rfanth, @claude
* build(deps): bump joi from 17.13.3 to 17.13.8 in /docsv (#8640) [@dependabot[bot]](https://github.com/apps/dependabot)
* build(deps): bump postcss from 8.5.14 to 8.5.28 in /docsv (#8639) [@dependabot[bot]](https://github.com/apps/dependabot)
* build(deps): bump axios from 1.16.1 to 1.20.0 in /docsv (#8630) [@dependabot[bot]](https://github.com/apps/dependabot)
* SparkSQL: accept a table identifier as the CONVERT TO DELTA target (#8517) @taslater, @claude

## New Contributors

* SparkSQL: accept a table identifier as the CONVERT TO DELTA target (#8517) @taslater, @claude
* build(deps): bump axios from 1.16.1 to 1.20.0 in /docsv (#8630) [@dependabot[bot]](https://github.com/apps/dependabot)
* build(deps): bump postcss from 8.5.14 to 8.5.28 in /docsv (#8639) [@dependabot[bot]](https://github.com/apps/dependabot)
* build(deps): bump joi from 17.13.3 to 17.13.8 in /docsv (#8640) [@dependabot[bot]](https://github.com/apps/dependabot)
* fix(mysql): parse KILL statements (#8584) @rfanth, @claude
* [@yuefdev](https://github.com/yuefdev) made their first contribution in [#8638](https://github.com/sqlfluff/sqlfluff/pull/8638)
* LT05: add a list_wrapping option to fill long lists (#8580) @devYRPauli, @claude
* [@luqmansen](https://github.com/luqmansen) made their first contribution in [#8633](https://github.com/sqlfluff/sqlfluff/pull/8633)
* [@nickita-khylkouski](https://github.com/nickita-khylkouski) made their first contribution in [#8473](https://github.com/sqlfluff/sqlfluff/pull/8473)
* Postgres: accept PG 16-17 utility options and ON/OFF/0/1 option values (#8604) @devYRPauli, @claude
* [@kovaacs](https://github.com/kovaacs) made their first contribution in [#8586](https://github.com/sqlfluff/sqlfluff/pull/8586)
* build(deps): bump shell-quote from 1.8.3 to 1.12.0 in /docsv (#8644) [@dependabot[bot]](https://github.com/apps/dependabot)
* LT05: Do not move a trailing comment that contains a template tag (#8617) @devYRPauli, @claude
* [@XerxesC-CN](https://github.com/XerxesC-CN) made their first contribution in [#8647](https://github.com/sqlfluff/sqlfluff/pull/8647)
* [@dheeraj-juvvadi](https://github.com/dheeraj-juvvadi) made their first contribution in [#8657](https://github.com/sqlfluff/sqlfluff/pull/8657)
* [@ColinHouse](https://github.com/ColinHouse) made their first contribution in [#8656](https://github.com/sqlfluff/sqlfluff/pull/8656)
* SparkSQL/Databricks: accept NOT NULL and COLLATE on a struct field (#8522) @taslater, @claude
* SparkSQL: support EXECUTE IMMEDIATE (#8515) @taslater, @claude
* Databricks: restore LIVE and STREAMING LIVE view support (#8513) @taslater, @claude
* fix(mysql): parse BEGIN...END bodies as compound statements (#8531) @rfanth, @claude
* DuckDB: Parse CHECKPOINT statements (#8674) @dheeraj-juvvadi, @claude
* fix(mysql): indent procedural bodies, conditions and assignment lists (#8682) @rfanth, @claude
* build(deps): bump rustls from 0.23.37 to 0.23.45 in /sqlfluffrs (#8684) [@dependabot[bot]](https://github.com/apps/dependabot)
* fix(mysql): parse CASE statements (#8689) @rfanth, @claude
* fix(mysql): Make FUNCTION/PROCEDURE parse and indent for MySQL/MariaDB declarations (#8692) @rfanth, @claude
* [@Abhidas747](https://github.com/Abhidas747) made their first contribution in [#8679](https://github.com/sqlfluff/sqlfluff/pull/8679)
* DuckDB: Parse list-comprehension position variables (#8676) @dheeraj-juvvadi, @claude
* [@joshmarkovic](https://github.com/joshmarkovic) made their first contribution in [#8726](https://github.com/sqlfluff/sqlfluff/pull/8726)
* Fix LT02 crash when implicit_indents = require collapses a line break (#8731) @WittierDinosaur, @claude
* LT09: Don't move meta segments out of the select clause (#8733) @WittierDinosaur, @claude
* SparkSQL: Support GROUP BY ALL and keys as an alias (#8730) @WittierDinosaur, @claude
* fix(postgres): preserve spacing after VARIADIC (#8623) (#8661) @mikamikasuki, mac
* Keep the null-safe equals operator when ST09 swaps operands (#8710) @Jackmeson1, @claude
* DuckDB: Parse CREATE OR REPLACE TYPE (#8698) @dheeraj-juvvadi, @claude
* [@Shahzeb-DataEngineer](https://github.com/Shahzeb-DataEngineer) made their first contribution in [#8715](https://github.com/sqlfluff/sqlfluff/pull/8715)
* [@fozcodes](https://github.com/fozcodes) made their first contribution in [#8574](https://github.com/sqlfluff/sqlfluff/pull/8574)
* Postgres: support ONLY in VACUUM and ANALYZE (#8712) @devanshranjan10, @claude
* Postgres: support ENFORCED / NOT ENFORCED constraint attribute (#8694) @devanshranjan10, @claude
* [@sai-sakalam](https://github.com/sai-sakalam) made their first contribution in [#8754](https://github.com/sqlfluff/sqlfluff/pull/8754)
* [@01zhas](https://github.com/01zhas) made their first contribution in [#8762](https://github.com/sqlfluff/sqlfluff/pull/8762)
* [@yousefissa](https://github.com/yousefissa) made their first contribution in [#8753](https://github.com/sqlfluff/sqlfluff/pull/8753)
* [@oxura](https://github.com/oxura) made their first contribution in [#8755](https://github.com/sqlfluff/sqlfluff/pull/8755)
* SparkSQL: Allow PRIOR as an identifier (#8758) @WittierDinosaur, @claude
* SparkSQL: Support chained LATERAL VIEW without AS (#8759) @WittierDinosaur, @claude
* SparkSQL: Support qualified star among function arguments (#8760) @WittierDinosaur, @claude
* [@yagruda](https://github.com/yagruda) made their first contribution in [#8775](https://github.com/sqlfluff/sqlfluff/pull/8775)
* [@CLCK0622](https://github.com/CLCK0622) made their first contribution in [#8772](https://github.com/sqlfluff/sqlfluff/pull/8772)
* [@pandasuwu](https://github.com/pandasuwu) made their first contribution in [#8768](https://github.com/sqlfluff/sqlfluff/pull/8768)
* Keep subquery and row-constructor parentheses in ST08 fixes (#8745) @Jackmeson1, @claude
* [@sovopr](https://github.com/sovopr) made their first contribution in [#8725](https://github.com/sqlfluff/sqlfluff/pull/8725)
* DuckDB: parse GROUPING SETS, CUBE and ROLLUP in GROUP BY (#8702) @devanshranjan10, @claude
* DuckDB: parse DESCRIBE and the extra SHOW forms (#8711) @devanshranjan10, @claude
* [@reyhaan07](https://github.com/reyhaan07) made their first contribution in [#8719](https://github.com/sqlfluff/sqlfluff/pull/8719)
* DuckDB: Parse CREATE MACRO IF NOT EXISTS (#8695) @dheeraj-juvvadi, @claude
* Load the --stdin-filename config in render (#8779) @Jackmeson1, @claude
* [@Lingikaushikreddy](https://github.com/Lingikaushikreddy) made their first contribution in [#8664](https://github.com/sqlfluff/sqlfluff/pull/8664)
* Keep the token text before a Jinja tag inside the token (#8615) @devYRPauli, @claude
* [@cyber-atharv](https://github.com/cyber-atharv) made their first contribution in [#8773](https://github.com/sqlfluff/sqlfluff/pull/8773)
* RF03: don't unqualify correlated references in APPLY / LATERAL subqueries (#8627) @FrankTub, @claude, Frank Tubbing
* fix(mysql): stop silent misparses from the catch-all typed-literal rule (#8610) @rfanth, @claude
* [@Uddoo](https://github.com/Uddoo) made their first contribution in [#8789](https://github.com/sqlfluff/sqlfluff/pull/8789)
* T-SQL: Support empty OVER () clause for PERCENTILE_CONT and PERCENTILE_DISC (#8740) (#8788) @XTZDevTEch, Tobias Richter
* Snowflake: Support bind variables in CREATE/ALTER SECRET options (#8802) @michal-swiatowy, @claude
* [@Dev-Engineer24](https://github.com/Dev-Engineer24) made their first contribution in [#8790](https://github.com/sqlfluff/sqlfluff/pull/8790)
* [@sunxiuguo](https://github.com/sunxiuguo) made their first contribution in [#8718](https://github.com/sqlfluff/sqlfluff/pull/8718)
* Keep aliases used in WINDOW and other SELECT clauses (AL05) (#8793) @Jackmeson1, @claude
* BigQuery: parse WITH expressions (#8620) @devYRPauli, @claude
* [@paneendrakumar0](https://github.com/paneendrakumar0) made their first contribution in [#8748](https://github.com/sqlfluff/sqlfluff/pull/8748)
* SparkSQL: Support CREATE FUNCTION with a SQL body (#8764) @WittierDinosaur, @claude
* [@TerraEnginner-dev](https://github.com/TerraEnginner-dev) made their first contribution in [#8786](https://github.com/sqlfluff/sqlfluff/pull/8786)
* Postgres: Support ALTER COLUMN SET EXPRESSION AS (#8705) (#8809) Elena Rostova
* [@dsilvadeepal](https://github.com/dsilvadeepal) made their first contribution in [#8807](https://github.com/sqlfluff/sqlfluff/pull/8807)
* build(deps): bump follow-redirects from 1.16.0 to 1.16.1 in /docsv (#8806) [@dependabot[bot]](https://github.com/apps/dependabot)
* build(deps): bump source-map-js from 1.2.1 to 1.2.2 in /docsv (#8845) [@dependabot[bot]](https://github.com/apps/dependabot)
* [@student-shivamm](https://github.com/student-shivamm) made their first contribution in [#8826](https://github.com/sqlfluff/sqlfluff/pull/8826)
* [@Duo-ee](https://github.com/Duo-ee) made their first contribution in [#8841](https://github.com/sqlfluff/sqlfluff/pull/8841)
* Preserve select order for positional column bindings in ST06 (#8795) @Jackmeson1, @claude
* fix(mysql): add lexer support for DELIMITER and SOURCE, plus related fixes in Rust and Python (#8797) @rfanth, @claude
* Fix silent miss on repeated CTE wildcards in set expressions (AM07) (#8542) (#8827) @XTZDevTEch, Tobias Richter
* [@rawsun007](https://github.com/rawsun007) made their first contribution in [#8842](https://github.com/sqlfluff/sqlfluff/pull/8842)
* Keep following statements executable when CV06 moves a semicolon (#8811) @Jackmeson1, @claude
* [@Insecshin](https://github.com/Insecshin) made their first contribution in [#8774](https://github.com/sqlfluff/sqlfluff/pull/8774)
* [@ryanakml](https://github.com/ryanakml) made their first contribution in [#8641](https://github.com/sqlfluff/sqlfluff/pull/8641)
* [@victorwon2001](https://github.com/victorwon2001) made their first contribution in [#8796](https://github.com/sqlfluff/sqlfluff/pull/8796)
* [@ozenyunus35](https://github.com/ozenyunus35) made their first contribution in [#8830](https://github.com/sqlfluff/sqlfluff/pull/8830)
* Databricks: allow %-prefixed body lines in a magic cell (#8545) @taslater, @claude
* Databricks: parse inline FLOW clauses on streaming tables (#8520) @taslater, @claude
* Databricks: support SHOW GRANTS (#8516) @taslater, @claude
* Placeholder templater: add a Databricks parameter style (#8544) @taslater, @claude
* [@manjirisharma](https://github.com/manjirisharma) made their first contribution in [#8837](https://github.com/sqlfluff/sqlfluff/pull/8837)
* [@hector2394](https://github.com/hector2394) made their first contribution in [#8838](https://github.com/sqlfluff/sqlfluff/pull/8838)
* fix: support Click 8.5.0 (#8648) @Sameera-14, @WittierDinosaur
* [@normaltank](https://github.com/normaltank) made their first contribution in [#8703](https://github.com/sqlfluff/sqlfluff/pull/8703)
* Databricks: support GEOGRAPHY and GEOMETRY types (#8851) @taslater, @claude
* SparkSQL/Databricks: accept keywords used as identifiers, JSON path wildcards and bracketed set operands (#8846) @taslater, @claude
* Databricks: support SQL scripting and stored procedures (#8847) @taslater, @claude
* fix(trino): parse TRUNCATE TABLE statements (#8858) @Duo-ee, adenyoung
* fix(redshift): parse SHOW statements (#8857) @Duo-ee, adenyoung
* [@555aaditya](https://github.com/555aaditya) made their first contribution in [#8865](https://github.com/sqlfluff/sqlfluff/pull/8865)
* perf(reflow): find alignment siblings in a single walk (#8869) @Duo-ee, adenyoung
* SparkSQL: Support named parameter markers (#8765) @WittierDinosaur, @claude
* [@askarshabdanov1-collab](https://github.com/askarshabdanov1-collab) made their first contribution in [#8880](https://github.com/sqlfluff/sqlfluff/pull/8880)
* Bracketed: drop the redundant trailing gap match (#8848) @WittierDinosaur, @claude, Danny Jones
* [@kennywu411-dev](https://github.com/kennywu411-dev) made their first contribution in [#8903](https://github.com/sqlfluff/sqlfluff/pull/8903)
* Add indented_using_on_newline to indent ON/USING below a join target on its own line (#8864) @pjpscriv, [@cubic-dev-ai[bot]](https://github.com/apps/cubic-dev-ai)
* [@sugarzzzcccsss](https://github.com/sugarzzzcccsss) made their first contribution in [#8911](https://github.com/sqlfluff/sqlfluff/pull/8911)
* [@bekoenig](https://github.com/bekoenig) made their first contribution in [#8908](https://github.com/sqlfluff/sqlfluff/pull/8908)
* [@pranaysb](https://github.com/pranaysb) made their first contribution in [#8890](https://github.com/sqlfluff/sqlfluff/pull/8890)
* Databricks: support Unity Catalog SHOW, DESCRIBE, privileges and tags (#8862) @taslater, @claude
* fix(redshift): replace postgres-only statements with Redshift grammar (#8856) @Duo-ee, adenyoung
* [@bigbuger](https://github.com/bigbuger) made their first contribution in [#8812](https://github.com/sqlfluff/sqlfluff/pull/8812)
* [@zhangxinyao88](https://github.com/zhangxinyao88) made their first contribution in [#8898](https://github.com/sqlfluff/sqlfluff/pull/8898)
* [@Pyhroff](https://github.com/Pyhroff) made their first contribution in [#8902](https://github.com/sqlfluff/sqlfluff/pull/8902)
* [@YashG1836](https://github.com/YashG1836) made their first contribution in [#8923](https://github.com/sqlfluff/sqlfluff/pull/8923)
* Preserve expression precedence when ST02 negates a CASE (#8867) @Jackmeson1, @claude
* linter: surface the expected grammar in unparsable messages (#8558) @taslater, @claude
* Include source positions for templated diagnostics (#8697) @dheeraj-juvvadi, @claude
* [@pujitha24](https://github.com/pujitha24) made their first contribution in [#8917](https://github.com/sqlfluff/sqlfluff/pull/8917)
* SparkSQL: Support multi-column TABLE() arguments (#8761) @WittierDinosaur, @claude

## [4.4.0] - 2026-10-02

## Highlights

This minor release introduces SQLMesh integration, new linting and formatting
options, and a refreshed documentation site, alongside a broad set of dialect
improvements and bug fixes.

* **SQLMesh projects can now use SQLFluff through the new
  `sqlfluff-templater-sqlmesh` plugin.** The optional templater brings SQLFluff
  linting to SQLMesh models, with support for model definitions and macro
  rendering.
* **Two recent rules offer additional opt-in conventions.** `CV13` encourages
  a pure `SELECT * FROM <cte>` passthrough as the final query in a CTE-based
  model, following the dbt convention. `TQ04` prefers `expression AS alias`
  over T-SQL's `alias = expression` syntax. Both are currently disabled by
  default and can be enabled with `force_enable = True`.
* **The CLI gains GitLab Code Quality output** through `--format gitlab`,
  allowing findings to appear directly in GitLab merge requests. This joins
  the existing SARIF and GitHub annotation formats for integrating SQLFluff
  into CI.
* **The Jinja templater now supports custom delimiters**, including the
  `<% ... %>` syntax used by Snowflake CLI. `LT15` also gains an optional
  minimum number of blank lines between statements.
* **[docs.sqlfluff.com](https://docs.sqlfluff.com) has migrated to a new
  documentation format.** The site is more responsive, easier to search,
  and supports dark mode, with a design that fits the rest of the SQLFluff
  project.

Beyond that, this release expands parsing support across Snowflake,
MariaDB/MySQL, ClickHouse, PostgreSQL, Oracle, Databricks, Flink, Athena,
SQLite, Trino, and other dialects. Rule and templater fixes improve
reliability, reduce false positives, and prevent unsafe autofixes.

This release also includes first-time contributions from **forty-three**
new contributors. Thank you all for your contributions. 🏆

## What’s Changed

* Make stable the default docs landing version [#8631](https://github.com/sqlfluff/sqlfluff/pull/8631) [@alanmcruickshank](https://github.com/alanmcruickshank)
* build(deps): bump github/issue-labeler from 3.4 to 3.5 in the github-actions group (#8618) [@dependabot[bot]](https://github.com/apps/dependabot)
* fix(AM02): preserve UNION's existing case instead of forcing a hardcoded one [#8534](https://github.com/sqlfluff/sqlfluff/pull/8534) [@udsy19](https://github.com/udsy19)
* Redshift: parse array accessors in SUPER paths in the FROM clause [#8526](https://github.com/sqlfluff/sqlfluff/pull/8526) [@adhavan18](https://github.com/adhavan18)
* Prepare docs URL parity and production indexing [#8629](https://github.com/sqlfluff/sqlfluff/pull/8629) [@alanmcruickshank](https://github.com/alanmcruickshank)
* ci: fix mypy type annotation for "subclass" [#8621](https://github.com/sqlfluff/sqlfluff/pull/8621) [@keraion](https://github.com/keraion)
* docs: refine historical versions index [#8609](https://github.com/sqlfluff/sqlfluff/pull/8609) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Databricks: support Unity Catalog volume privileges in GRANT and REVOKE (#8512) @taslater, @claude
* fix(mysql): parse DO statements (#8582) @rfanth, @claude
* Oracle: allow DELETE without the optional FROM keyword (#8576) @MrDKOz, [@cubic-dev-ai[bot]](https://github.com/apps/cubic-dev-ai)
* StarRocks: support PARTITION BY LIST (#8555) [#8595](https://github.com/sqlfluff/sqlfluff/pull/8595) [@mishra-prince](https://github.com/mishra-prince)
* feat(clickhouse): add support for projections [#8585](https://github.com/sqlfluff/sqlfluff/pull/8585) [@AndrewKurg](https://github.com/AndrewKurg)
* Hive/Impala: support the NULL-safe equals operator `<=>` (#8575) @remilepriol, @claude
* fix(RF01): allow Trino ROW access for single table targets [#8475](https://github.com/sqlfluff/sqlfluff/pull/8475) [@dennisimoo](https://github.com/dennisimoo)
* Trino: support SHOW, DESCRIBE and EXPLAIN ANALYZE statements [#8540](https://github.com/sqlfluff/sqlfluff/pull/8540) [@adhavan18](https://github.com/adhavan18)
* Snowflake: Support ROW_TIMESTAMP_DEFAULT and trailing commas in table column definitions [#8472](https://github.com/sqlfluff/sqlfluff/pull/8472) [@itzzdev09](https://github.com/itzzdev09)
* Postgres: support SET ACCESS METHOD on tables and materialized views [#8436](https://github.com/sqlfluff/sqlfluff/pull/8436) [@Mynk11](https://github.com/Mynk11)
* Apply an inner .sqlfluffignore below its own directory on a relative path [#8429](https://github.com/sqlfluff/sqlfluff/pull/8429) [@devYRPauli](https://github.com/devYRPauli)
* Snowflake: ALTER USER policy attachment (AUTHENTICATION/PASSWORD/SESSION POLICY) and WORKLOAD_IDENTITY (#8367) @cotsupa, @claude
* Snowflake: inherited grants (GRANT/REVOKE INHERITED), CREATE SEMANTIC VIEW and CREATE DATABASE ROLE privileges (#8366) @cotsupa, @claude
* Trino: accept the DISTINCT qualifier on INTERSECT and EXCEPT (#8532) @maksimtech, Claude Opus 5
* fix(cli): respect output_line_length in the rules listing [#8529](https://github.com/sqlfluff/sqlfluff/pull/8529) [@ddy314](https://github.com/ddy314)
* ClickHouse: accept the DISTINCT qualifier on INTERSECT and EXCEPT (#8533) @maksimtech, Claude Opus 5
* Placeholder: ignore embedded colons in colon_optional_quotes (#8566) @devYRPauli, @claude
* ST04: keep the space before the outer END when flattening (#8568) @devYRPauli, @claude
* fix(snowflake): stop scripting IF terminators leaking into CASE expressions (#8468) @michal-swiatowy, @claude
* Oracle: parse the SQL*Plus SHOW command (#8484) @itzzdev09, @claude
* feat(clickhouse): add support for underscores in numeric literals and for hex and binary numeric literals [#8537](https://github.com/sqlfluff/sqlfluff/pull/8537) [@AndrewKurg](https://github.com/AndrewKurg)
* feat(clickhouse): add support for IS NOT DISTINCT FROM operator (<=>) [#8528](https://github.com/sqlfluff/sqlfluff/pull/8528) [@AndrewKurg](https://github.com/AndrewKurg)
* Databricks: require SEQUENCE BY in a CREATE FLOW REPLACE USING spec (#8460) @devYRPauli, @claude
* fix: raise a clear error instead of crashing on a non-table `rules` value in pyproject.toml [#8493](https://github.com/sqlfluff/sqlfluff/pull/8493) [@udsy19](https://github.com/udsy19)
* fix(mysql): support multiple variables and expression defaults in DEC… (#8538) @rfanth, @claude
* fix(mysql): allow CALL without parentheses (#8539) @rfanth, @claude
* docs(parser): drop the stale tf arg from RustParser.parse's docstring [#8530](https://github.com/sqlfluff/sqlfluff/pull/8530) [@simpleqt](https://github.com/simpleqt)
* Databricks: support MANAGED LOCATION on CREATE CATALOG (#8511) @taslater, @claude
* SparkSQL: allow DESCRIBE HISTORY and DESCRIBE DETAIL as relations (#8514) @taslater, @claude
* Snowflake: add CREATE / ALTER SESSION POLICY statements (#8487) @cotsupa, @claude
* Support ClickHouse materialized CTE [#8497](https://github.com/sqlfluff/sqlfluff/pull/8497) [@dolik-rce](https://github.com/dolik-rce)
* fix(snowflake): parse key=>value USING params in EXECUTE IMMEDIATE FROM [#8518](https://github.com/sqlfluff/sqlfluff/pull/8518) [@udsy19](https://github.com/udsy19)
* Oracle: support PERCENT in the FETCH clause (#8489) @itzzdev09, @claude
* SparkSQL: accept DESC as an abbreviation for DESCRIBE HISTORY and DETAIL (#8510) @taslater, @claude
* Postgres: support COPY options added in PostgreSQL 15-18 (#8488) @itzzdev09, @claude
* Snowflake: support EXECUTE DBT PROJECT statement [#8504](https://github.com/sqlfluff/sqlfluff/pull/8504) [@davis0178](https://github.com/davis0178)
* Databricks: allow a magic cell body after a single-line magic directive [#8507](https://github.com/sqlfluff/sqlfluff/pull/8507) [@taslater](https://github.com/taslater)
* fix(doris): parse aggregate-type column definitions with DEFAULT/COMMENT/NOT NULL [#8500](https://github.com/sqlfluff/sqlfluff/pull/8500) [@udsy19](https://github.com/udsy19)
* Databricks: allow a materialized view to declare only expectations (#8508) @taslater, @claude
* Snowflake: support empty DEFAULT_SECONDARY_ROLES list and ALTER USER SET DEFAULT_SECONDARY_ROLES (#8486) @cotsupa, @claude
* fix(snowflake): allow arbitrary expressions in EXECUTE IMMEDIATE (#8470) @michal-swiatowy, @claude
* fix(snowflake): allow CREATE STREAM APPEND_ONLY/SHOW_INITIAL_ROWS in either order (#8469) @michal-swiatowy, @claude
* Databricks: support PRIVATE streaming tables and CREATE FLOW append flows (#8509) @taslater, @claude
* fix(config): preserve nested TOML templater context arrays [#8477](https://github.com/sqlfluff/sqlfluff/pull/8477) [@dennisimoo](https://github.com/dennisimoo)
* fix(diff-quality): skip linting when no eligible files remain [#8476](https://github.com/sqlfluff/sqlfluff/pull/8476) [@dennisimoo](https://github.com/dennisimoo)
* fix: preserve conversions in dotted Python template variables [#8464](https://github.com/sqlfluff/sqlfluff/pull/8464) [@Yukibei](https://github.com/Yukibei)
* Parse redundant brackets around a join used as a join target [#8393](https://github.com/sqlfluff/sqlfluff/pull/8393) [@chiruu12](https://github.com/chiruu12)
* Snowflake: DCM DEFINE gaps (DEFINE PIPE, DEFINE FILE FORMAT, external stages in DEFINE STAGE) (#8365) @cotsupa, @claude
* fix(CV11): support MySQL-family CONVERT(expr, type) argument order (#8171) [#8449](https://github.com/sqlfluff/sqlfluff/pull/8449) [@eminsk](https://github.com/eminsk)
* TSQL: support touching table alias column lists [#8451](https://github.com/sqlfluff/sqlfluff/pull/8451) [@be-student](https://github.com/be-student)
* fix(ST06): don't reorder select targets when it would displace comments [#8296](https://github.com/sqlfluff/sqlfluff/pull/8296) [@sjh9714](https://github.com/sjh9714)
* fix: map deprecated semicolon_newline onto CV06 multiline_newline [#8295](https://github.com/sqlfluff/sqlfluff/pull/8295) [@dgvj-work](https://github.com/dgvj-work)
* Snowflake: Fix SEMANTIC_VIEW bracket spacing [#8459](https://github.com/sqlfluff/sqlfluff/pull/8459) [@jaysobel](https://github.com/jaysobel)
* feat: Support GitLab Code Quality output format [#8372](https://github.com/sqlfluff/sqlfluff/pull/8372) [@sam-mosleh](https://github.com/sam-mosleh)
* fix(tests): expand XDG config home variable [#8461](https://github.com/sqlfluff/sqlfluff/pull/8461) [@rubytobi](https://github.com/rubytobi)
* Postgres: support MERGE ... RETURNING (PostgreSQL 17) [#8424](https://github.com/sqlfluff/sqlfluff/pull/8424) [@Mynk11](https://github.com/Mynk11)
* Locate the where clause in CV12 instead of assuming it is last [#8431](https://github.com/sqlfluff/sqlfluff/pull/8431) [@devYRPauli](https://github.com/devYRPauli)
* fix(oracle): support IF NOT EXISTS on CREATE SEQUENCE (#8441) @Kunal8954, @claude
* Snowflake: Parse SEMANTIC_VIEW queries [#8447](https://github.com/sqlfluff/sqlfluff/pull/8447) [@jaysobel](https://github.com/jaysobel)
* Snowflake: fix EXCEPTION handler indentation (#8453) @saime428, @claude
* DuckDB: parse INSTALL and LOAD extension statements [#8438](https://github.com/sqlfluff/sqlfluff/pull/8438) [@devYRPauli](https://github.com/devYRPauli)
* AM04: anchor violations on the wildcard, not the whole SELECT statement [#8410](https://github.com/sqlfluff/sqlfluff/pull/8410) [@rbeilvert](https://github.com/rbeilvert)
* Don't assert-crash the analyzer on a non-lambda `->` operator [#8399](https://github.com/sqlfluff/sqlfluff/pull/8399) [@winklemad](https://github.com/winklemad)
* fix(docsv): resolve RST migration rendering artifacts (#8340) @alanmcruickshank, Alan Cruickshank, @cursoragent
* LT15: add minimum_empty_lines_between_statements [#8282](https://github.com/sqlfluff/sqlfluff/pull/8282) [@adhavan18](https://github.com/adhavan18)
* LT01: don't glue sign indicators into an inline comment marker [#8395](https://github.com/sqlfluff/sqlfluff/pull/8395) [@dylanpulver](https://github.com/dylanpulver)
* Oracle: add missing constraint modifiers [#8434](https://github.com/sqlfluff/sqlfluff/pull/8434) [@saulotoledo](https://github.com/saulotoledo)
* Snowflake: RESOURCE MONITOR gaps (IF NOT EXISTS position, quoted monitor names) (#8370) @cotsupa, @claude
* Oracle: Add support for IF NOT EXISTS clause in CREATE INDEX statement [#8445](https://github.com/sqlfluff/sqlfluff/pull/8445) [@saulotoledo](https://github.com/saulotoledo)
* SQLite: add ATTACH, DETACH, VACUUM, REINDEX and ANALYZE statements [#8427](https://github.com/sqlfluff/sqlfluff/pull/8427) [@Mynk11](https://github.com/Mynk11)
* fix(reflow): anchor duplicate-whitespace fixes on the whitespace removed [#8419](https://github.com/sqlfluff/sqlfluff/pull/8419) [@winklemad](https://github.com/winklemad)
* ci: pass newVersionNumber through env in the release workflow (#8375) @WAHIB-EL-KHADIRI, @claude
* feat(docs): permalink redirects and mixed-builder version picker (#8412) @alanmcruickshank, Alan Cruickshank, @claude
* Redshift: Scoped permissions [#8402](https://github.com/sqlfluff/sqlfluff/pull/8402) [@adam-eljasiak](https://github.com/adam-eljasiak)
* Fix RF05 crash and false positive on an all-underscore identifier [#8422](https://github.com/sqlfluff/sqlfluff/pull/8422) [@devYRPauli](https://github.com/devYRPauli)
* Oracle: add column-level USING INDEX support [#8426](https://github.com/sqlfluff/sqlfluff/pull/8426) [@saulotoledo](https://github.com/saulotoledo)
* Snowflake: event table WITH-less clauses, external table gaps (DELTA, USING TEMPLATE, row access ON), SHOW/DESC table variants (#8353) @davidfierro, @claude
* build(deps): bump MatteoGabriele/agentscan-action from 2.4.0 to 2.5.0 in the github-actions group (#8421) [@dependabot[bot]](https://github.com/apps/dependabot)
* Snowflake: adaptive and interactive warehouse actions, name-less ALTER WAREHOUSE, ALTER SHARE SET COMMENT, CREATE OR ALTER SHARE (#8360) @davidfierro, @claude
* fix(parser): Bracketed no longer matches empty brackets when content is required (#8406) @cotsupa, @claude
* build(deps): bump the github-actions group with 16 updates (#8405) [@dependabot[bot]](https://github.com/apps/dependabot), @rubytobi
* feat(snowflake): add grammar for alert DDL (#8420) @adimalkar, @claude
* docs: fix PyPI publishing workflow link [#8413](https://github.com/sqlfluff/sqlfluff/pull/8413) [@cky0331](https://github.com/cky0331)
* Snowflake: CREATE DATA METRIC FUNCTION, TABLE(...) parameter signatures, MEMOIZABLE and other CREATE FUNCTION options (#8352) @davidfierro, @claude
* fix(reflow): ignore alignment predecessors from other lines (#8411) @adimalkar, @claude
* Snowflake: custom incremental dynamic tables (CUSTOM_INCREMENTAL, unbounded CHANGES, BACKFILL FROM, START AT) (#8403) @davidfierro, @claude
* fix(CV11): preserve the full operand of a shorthand cast [#8392](https://github.com/sqlfluff/sqlfluff/pull/8392) [@winklemad](https://github.com/winklemad)
* Clickhouse: support CONSTRAINT ... CHECK/ASSUME table constraints (#8388) @pelovett, [@cubic-dev-ai[bot]](https://github.com/apps/cubic-dev-ai)
* feat: support custom Jinja delimiters for Snowflake CLI [#8277](https://github.com/sqlfluff/sqlfluff/pull/8277) [@JoeJoeflyn](https://github.com/JoeJoeflyn)
* fix: Parse MySQL IF statements as ordered compound statements [#8380](https://github.com/sqlfluff/sqlfluff/pull/8380) [@mvanhorn](https://github.com/mvanhorn)
* fix(ci): update actions and configure dependabot [#8400](https://github.com/sqlfluff/sqlfluff/pull/8400) [@rubytobi](https://github.com/rubytobi)
* docs(rust): refresh AGENTS.md status and fix three stale symbol names (#8374) @davidfierro, @claude
* Snowflake: accept the exception name on RAISE (#8386) @nsparks-stars, @claude
* correct typo: seleect -> select [#8381](https://github.com/sqlfluff/sqlfluff/pull/8381) [@aecoleman](https://github.com/aecoleman)
* Snowflake Scripting: WHILE/LOOP/REPEAT/CASE control flow (#8344) @davidfierro, @claude
* fix(redshift): parse SELECT EXCLUDE after the full select list [#8270](https://github.com/sqlfluff/sqlfluff/pull/8270) [@dgvj-work](https://github.com/dgvj-work)
* fix(CV12): preserve SQLite outer join semantics [#8203](https://github.com/sqlfluff/sqlfluff/pull/8203) [@dev-willbird1936](https://github.com/dev-willbird1936)
* Snowflake: managed MCP servers (CREATE/DROP/SHOW/DESCRIBE MCP SERVER, USAGE grants) (#8369) @cotsupa, @claude
* Snowflake: governance policies on views and ALTER VIEW gaps (#8342) @davidfierro, @claude
* Snowflake: mixed GROUPING SETS in GROUP BY, PIVOT aggregate alias, UNPIVOT IN-list aliases (#8351) @davidfierro, @claude
* Add rule CV13: final SELECT of a CTE model should be `SELECT * FROM ...` (dbt convention) (#7976) @youdie006, @alanmcruickshank
* fix(rust): Parser parity across Ref errors, arena-tree panics, regex case folding, and indentation config [#8244](https://github.com/sqlfluff/sqlfluff/pull/8244) [@rubytobi](https://github.com/rubytobi)
* Snowflake: DYNAMIC TABLE column level actions and governance clauses (#8343) @davidfierro, @claude
* Snowflake: PROCEDURE gaps (TEMP, argument direction, RESTRICTED CALLER, anonymous procedures, CALL INTO) (#8311) @davidfierro, @claude
* docs: explain how to find layout segment types (#8299) @Himanshuagrawal4, Alan Cruickshank, @claude
* CV11: leave CONVERT alone on mysql, where the arguments are reversed [#8283](https://github.com/sqlfluff/sqlfluff/pull/8283) [@adhavan18](https://github.com/adhavan18)
* feat(postgres): support GENERATED ALWAYS AS (...) VIRTUAL (#8139) [#8146](https://github.com/sqlfluff/sqlfluff/pull/8146) [@aznikline](https://github.com/aznikline)
* Add SECOND(S) unreserved keyword to dialect_databricks_keywords.py [#8303](https://github.com/sqlfluff/sqlfluff/pull/8303) [@ridgeamaro-1](https://github.com/ridgeamaro-1)
* Snowflake: data governance policies on tables (projection/aggregation/join policy, contacts, COPY TAGS, storage lifecycle) (#8305) @davidfierro, @claude
* refactor(docsv): replace usage/index stub with sidebar section group (#8337) @alanmcruickshank, Alan Cruickshank, @claude
* fix(docsv): inline starter config to remove Sphinx cross-dependency (#8338) @alanmcruickshank, Alan Cruickshank, @claude
* fix(docsv): update stale content across 5 pages (#8339) @alanmcruickshank, Alan Cruickshank, @claude
* Athena: parse USING EXTERNAL FUNCTION UDF declarations [#8263](https://github.com/sqlfluff/sqlfluff/pull/8263) [@davidpavlovschi](https://github.com/davidpavlovschi)
* docs(vitepress): populate missing sections and add internal API auto-docs (#8320) @alanmcruickshank, Alan Cruickshank, @claude
* Improve versioned docs publishing: manual republish, pre-upload validation (#8319) @alanmcruickshank, Alan Cruickshank
* MariaDB: support IF [NOT] EXISTS on CREATE/ALTER/DROP SEQUENCE (#8288) @mrsinham, Julien LEFEVRE
* MariaDB: support IF EXISTS on standalone DROP INDEX (#8290) @mrsinham, Alan Cruickshank, @alanmcruickshank, Julien LEFEVRE
* Snowflake: new DYNAMIC TABLE clauses (SCHEDULER, FROZEN WHERE, REFRESH USING, EXECUTE AS USER, iceberg options) (#8308) @davidfierro, @claude
* Snowflake: MATERIALIZED VIEW gaps (CLUSTER BY, INTERACTIVE, UNSET COMMENT/TAG fixes) (#8307) @davidfierro, @claude
* MariaDB: support NEXT VALUE FOR / PREVIOUS VALUE FOR sequence value expressions (#8318) @mrsinham, Julien LEFEVRE
* Dialect/flink improvements [#7333](https://github.com/sqlfluff/sqlfluff/pull/7333) [@kalanyuz](https://github.com/kalanyuz)
* feat: Add SQLMesh templater (#7722) @barradasCouto, @claude, @keraion, @WittierDinosaur
* Snowflake: CREATE/ALTER TABLE gaps (schema evolution, generated columns, constraint actions, search optimization ON) (#8306) @davidfierro, @claude
* docs(vitepress): rework the version picker and warn on stale docs (#8300) @alanmcruickshank, Alan Cruickshank
* MariaDB: support PARTITION BY SYSTEM_TIME on system-versioned tables (#8313) @mrsinham, Julien LEFEVRE
* Snowflake: TASK gaps (identifier valued parameters, ALTER TASK actions, EXECUTE TASK options) (#8310) @davidfierro, @claude
* Snowflake: STREAM gaps (WITH TAG, AT(STREAM =>), ON EVENT TABLE, CREATE OR ALTER, clone COPY GRANTS) (#8309) @davidfierro, @claude
* fix(mysql): parse charset and collation names as dedicated segments (#8314) @mrsinham, Julien LEFEVRE
* Migrate deprecated rules:max_line_length into the core section [#8271](https://github.com/sqlfluff/sqlfluff/pull/8271) [@Eljees](https://github.com/Eljees)
* MariaDB: support DELETE HISTORY on system-versioned tables (#8312) @mrsinham, Julien LEFEVRE
* docs(vitepress): adopt the shared SQLFluff design system (#8289) @alanmcruickshank, Alan Cruickshank, @claude
* fix(clickhouse): a couple of fixes for the `CREATE DICTIONARY` statement [#8298](https://github.com/sqlfluff/sqlfluff/pull/8298) [@AndrewKurg](https://github.com/AndrewKurg)
* MariaDB: support IF EXISTS on ALTER TABLE (table level and DROP PARTITION) (#8287) @mrsinham, Julien LEFEVRE
* MariaDB: support IF NOT EXISTS on CREATE VIEW (#8291) @mrsinham, Julien LEFEVRE
* MariaDB: support temporal tables (system-versioned and application-time periods) (#8293) @mrsinham, Julien LEFEVRE

## New Contributors

* [@Eljees](https://github.com/Eljees) made their first contribution in [#8271](https://github.com/sqlfluff/sqlfluff/pull/8271)
* [@barradasCouto](https://github.com/barradasCouto) made their first contribution in [#7722](https://github.com/sqlfluff/sqlfluff/pull/7722)
* [@ridgeamaro-1](https://github.com/ridgeamaro-1) made their first contribution in [#8303](https://github.com/sqlfluff/sqlfluff/pull/8303)
* [@aznikline](https://github.com/aznikline) made their first contribution in [#8146](https://github.com/sqlfluff/sqlfluff/pull/8146)
* [@Himanshuagrawal4](https://github.com/Himanshuagrawal4) made their first contribution in [#8299](https://github.com/sqlfluff/sqlfluff/pull/8299)
* [@youdie006](https://github.com/youdie006) made their first contribution in [#7976](https://github.com/sqlfluff/sqlfluff/pull/7976)
* [@cotsupa](https://github.com/cotsupa) made their first contribution in [#8369](https://github.com/sqlfluff/sqlfluff/pull/8369)
* [@dgvj-work](https://github.com/dgvj-work) made their first contribution in [#8270](https://github.com/sqlfluff/sqlfluff/pull/8270)
* [@aecoleman](https://github.com/aecoleman) made their first contribution in [#8381](https://github.com/sqlfluff/sqlfluff/pull/8381)
* [@nsparks-stars](https://github.com/nsparks-stars) made their first contribution in [#8386](https://github.com/sqlfluff/sqlfluff/pull/8386)
* [@pelovett](https://github.com/pelovett) made their first contribution in [#8388](https://github.com/sqlfluff/sqlfluff/pull/8388)
* [@winklemad](https://github.com/winklemad) made their first contribution in [#8392](https://github.com/sqlfluff/sqlfluff/pull/8392)
* [@adimalkar](https://github.com/adimalkar) made their first contribution in [#8411](https://github.com/sqlfluff/sqlfluff/pull/8411)
* [@cky0331](https://github.com/cky0331) made their first contribution in [#8413](https://github.com/sqlfluff/sqlfluff/pull/8413)
* [@devYRPauli](https://github.com/devYRPauli) made their first contribution in [#8422](https://github.com/sqlfluff/sqlfluff/pull/8422)
* [@adam-eljasiak](https://github.com/adam-eljasiak) made their first contribution in [#8402](https://github.com/sqlfluff/sqlfluff/pull/8402)
* [@WAHIB-EL-KHADIRI](https://github.com/WAHIB-EL-KHADIRI) made their first contribution in [#8375](https://github.com/sqlfluff/sqlfluff/pull/8375)
* [@Mynk11](https://github.com/Mynk11) made their first contribution in [#8427](https://github.com/sqlfluff/sqlfluff/pull/8427)
* [@dylanpulver](https://github.com/dylanpulver) made their first contribution in [#8395](https://github.com/sqlfluff/sqlfluff/pull/8395)
* [@rbeilvert](https://github.com/rbeilvert) made their first contribution in [#8410](https://github.com/sqlfluff/sqlfluff/pull/8410)
* [@saime428](https://github.com/saime428) made their first contribution in [#8453](https://github.com/sqlfluff/sqlfluff/pull/8453)
* [@jaysobel](https://github.com/jaysobel) made their first contribution in [#8447](https://github.com/sqlfluff/sqlfluff/pull/8447)
* [@Kunal8954](https://github.com/Kunal8954) made their first contribution in [#8441](https://github.com/sqlfluff/sqlfluff/pull/8441)
* [@sam-mosleh](https://github.com/sam-mosleh) made their first contribution in [#8372](https://github.com/sqlfluff/sqlfluff/pull/8372)
* [@sjh9714](https://github.com/sjh9714) made their first contribution in [#8296](https://github.com/sqlfluff/sqlfluff/pull/8296)
* [@be-student](https://github.com/be-student) made their first contribution in [#8451](https://github.com/sqlfluff/sqlfluff/pull/8451)
* [@eminsk](https://github.com/eminsk) made their first contribution in [#8449](https://github.com/sqlfluff/sqlfluff/pull/8449)
* [@chiruu12](https://github.com/chiruu12) made their first contribution in [#8393](https://github.com/sqlfluff/sqlfluff/pull/8393)
* [@Yukibei](https://github.com/Yukibei) made their first contribution in [#8464](https://github.com/sqlfluff/sqlfluff/pull/8464)
* [@dennisimoo](https://github.com/dennisimoo) made their first contribution in [#8476](https://github.com/sqlfluff/sqlfluff/pull/8476)
* [@michal-swiatowy](https://github.com/michal-swiatowy) made their first contribution in [#8469](https://github.com/sqlfluff/sqlfluff/pull/8469)
* [@taslater](https://github.com/taslater) made their first contribution in [#8509](https://github.com/sqlfluff/sqlfluff/pull/8509)
* [@udsy19](https://github.com/udsy19) made their first contribution in [#8500](https://github.com/sqlfluff/sqlfluff/pull/8500)
* [@davis0178](https://github.com/davis0178) made their first contribution in [#8504](https://github.com/sqlfluff/sqlfluff/pull/8504)
* [@itzzdev09](https://github.com/itzzdev09) made their first contribution in [#8488](https://github.com/sqlfluff/sqlfluff/pull/8488)
* [@dolik-rce](https://github.com/dolik-rce) made their first contribution in [#8497](https://github.com/sqlfluff/sqlfluff/pull/8497)
* [@simpleqt](https://github.com/simpleqt) made their first contribution in [#8530](https://github.com/sqlfluff/sqlfluff/pull/8530)
* [@rfanth](https://github.com/rfanth) made their first contribution in [#8539](https://github.com/sqlfluff/sqlfluff/pull/8539)
* [@ddy314](https://github.com/ddy314) made their first contribution in [#8529](https://github.com/sqlfluff/sqlfluff/pull/8529)
* [@maksimtech](https://github.com/maksimtech) made their first contribution in [#8533](https://github.com/sqlfluff/sqlfluff/pull/8533)
* [@remilepriol](https://github.com/remilepriol) made their first contribution in [#8575](https://github.com/sqlfluff/sqlfluff/pull/8575)
* [@mishra-prince](https://github.com/mishra-prince) made their first contribution in [#8595](https://github.com/sqlfluff/sqlfluff/pull/8595)
* [@MrDKOz](https://github.com/MrDKOz) made their first contribution in [#8576](https://github.com/sqlfluff/sqlfluff/pull/8576)

## [4.3.0] - 2026-08-05

## Highlights

This minor release brings expanded BigQuery pipe-syntax support, a wave of
ClickHouse grammar additions, a new rule, and continued progress on the
Rust-backed parsing engine.

* BigQuery pipe syntax (`|>`) is now modelled natively as a postfix operation
  on selectables, so pipe queries can follow a `WITH` clause, use
  `EXCEPT`/`REPLACE` after a wildcard, and get correct indentation for
  `AGGREGATE`/`EXTEND` clauses.
* ClickHouse gains support for `TRUNCATE TABLES`/`TRUNCATE DATABASE`,
  `EXCHANGE`, the `REGEXP` operator, `GROUP BY WITH ROLLUP/CUBE/TOTALS`,
  multi-column `LIMIT BY`, and `ORDER BY ... WITH FILL ... INTERPOLATE`,
  among other additions.
* A new rule, `RF07`, flags window-clause references that shadow a `SELECT`
  alias.
* `lint`, `fix`, and `format` all gain a consistent `--quiet` output mode.
* This release introduces the first Rust-native lint rule detection
  (`CP01`, `CP03`, `CP04`), extending the Rust engine beyond parsing and into
  linting for the first time — a major step toward our broader performance
  goals. Alongside this, numerous parity fixes (bracket matching, error
  messages, cache invalidation) keep the Rust and Python engines in sync.

Beyond that, there are parser improvements across Oracle, PostgreSQL,
Snowflake, Databricks, T-SQL, MySQL/MariaDB, Teradata, Athena, DuckDB,
SQLite, Impala, and SparkSQL, plus rule fixes that remove false positives
from `RF01`-`RF03`, `AL05`, `AM04`, `CV10`, `CV12`, `ST06`, `ST07`, and
`PG01`.

This release also includes first-time contributions from **forty-seven**
new contributors. Thank you all for your contributions. 🏆

## What’s Changed

* fix(rust): avoid double allocation in pyo3 getters for collection fields (trim/type/escape) [#8247](https://github.com/sqlfluff/sqlfluff/pull/8247) [@rubytobi](https://github.com/rubytobi)
* fix(rust): match Rust parser bracket matching to Python's behaviour on crossed, unclosed, and dialect-specific brackets [#8243](https://github.com/sqlfluff/sqlfluff/pull/8243) [@rubytobi](https://github.com/rubytobi)
* fix: pass sync=True to GhApi in release script [#8281](https://github.com/sqlfluff/sqlfluff/pull/8281) [@alanmcruickshank](https://github.com/alanmcruickshank)
* feat(clickhouse): add support for ```TRUNCATE TABLES``` statement [#8279](https://github.com/sqlfluff/sqlfluff/pull/8279) [@AndrewKurg](https://github.com/AndrewKurg)
* Allows %TYPE column type references in TABLE returns for functions in Postgres [#8269](https://github.com/sqlfluff/sqlfluff/pull/8269) [@KuttKatrea](https://github.com/KuttKatrea)
* test(ST06): pin reordering of a qualified reference with a parameterised cast [#8276](https://github.com/sqlfluff/sqlfluff/pull/8276) [@adhavan18](https://github.com/adhavan18)
* fix: auto-detect cached_property names and invalidate on pos_marker change [#8274](https://github.com/sqlfluff/sqlfluff/pull/8274) [@JoeJoeflyn](https://github.com/JoeJoeflyn)
* Db2: parse COMMENT ON, multi-grantee GRANT and view WITH [NO] ROW MOVEMENT [#8262](https://github.com/sqlfluff/sqlfluff/pull/8262) [@davidpavlovschi](https://github.com/davidpavlovschi)
* CV12: don't fix join conditions when the join clause is templated [#8255](https://github.com/sqlfluff/sqlfluff/pull/8255) [@devanshranjan10](https://github.com/devanshranjan10)
* Support quiet output across lint, fix, and format [#8258](https://github.com/sqlfluff/sqlfluff/pull/8258) [@TrapsterDK](https://github.com/TrapsterDK)
* Fix Oracle SELECT INTO record field parsing [#8252](https://github.com/sqlfluff/sqlfluff/pull/8252) [@subotac](https://github.com/subotac)
* fix(ST02): preserve indexed expressions in NULL simplification [#8202](https://github.com/sqlfluff/sqlfluff/pull/8202) [@dev-willbird1936](https://github.com/dev-willbird1936)
* fix(sparksql): allow expression values in SET statements [#8187](https://github.com/sqlfluff/sqlfluff/pull/8187) [@Otto-Deviant1904](https://github.com/Otto-Deviant1904)
* Parse round-bracketed MAP types in Athena [#8246](https://github.com/sqlfluff/sqlfluff/pull/8246) [@davidpavlovschi](https://github.com/davidpavlovschi)
* Fix AL01 loop on bracketed column aliases [#8245](https://github.com/sqlfluff/sqlfluff/pull/8245) [@davidpavlovschi](https://github.com/davidpavlovschi)
* Snowflake: parse ADAPTIVE refresh mode, INITIALIZATION_WAREHOUSE, and streams on dynamic tables [#8241](https://github.com/sqlfluff/sqlfluff/pull/8241) [@adhavan18](https://github.com/adhavan18)
* test(ST11): pin the UNNEST + deeply nested struct case from #6997 [#8240](https://github.com/sqlfluff/sqlfluff/pull/8240) [@adhavan18](https://github.com/adhavan18)
* fix(rust): lexer/parser divergences in trim_chars inheritance and escape_replacements handling [#8224](https://github.com/sqlfluff/sqlfluff/pull/8224) [@rubytobi](https://github.com/rubytobi)
* fix(rust): match Python's parse-error message text (Sequence wording, token class/repr, grammar repr truncation) [#8225](https://github.com/sqlfluff/sqlfluff/pull/8225) [@rubytobi](https://github.com/rubytobi)
* duckdb: parse USING SAMPLE / TABLESAMPLE [#8229](https://github.com/sqlfluff/sqlfluff/pull/8229) [@hdimer](https://github.com/hdimer)
* ST07: don't fix when a USING column is referenced unqualified [#8175](https://github.com/sqlfluff/sqlfluff/pull/8175) [@vidigoat](https://github.com/vidigoat)
*  feat(clickhouse): add support for REGEXP operator [#8235](https://github.com/sqlfluff/sqlfluff/pull/8235) [@AndrewKurg](https://github.com/AndrewKurg)
* BigQuery: parse EXCEPT/REPLACE after a wildcard on an array element [#8194](https://github.com/sqlfluff/sqlfluff/pull/8194) [@adhavan18](https://github.com/adhavan18)
* CV10: don't corrupt string literals that use quote-doubling escapes (fixes #8179) [#8193](https://github.com/sqlfluff/sqlfluff/pull/8193) [@rahul188](https://github.com/rahul188)
* perf(rust): frame-free terminal evaluation [#8168](https://github.com/sqlfluff/sqlfluff/pull/8168) [@rubytobi](https://github.com/rubytobi)
* fix(dialects/oracle): support positional substitution variables (&1, &&1) [#8233](https://github.com/sqlfluff/sqlfluff/pull/8233) [@felipeatom](https://github.com/felipeatom)
* rust(fix): Resolve two codegen-determinism hazards (id-cache collisions and unsorted currency-symbol regex) [#8226](https://github.com/sqlfluff/sqlfluff/pull/8226) [@rubytobi](https://github.com/rubytobi)
* Databricks: config to stop ST12 flagging command cell delimiters as consecutive terminators [#8197](https://github.com/sqlfluff/sqlfluff/pull/8197) [@tsedeus](https://github.com/tsedeus)
* feat(clickhouse): add support for EXCHANGE statement [#8221](https://github.com/sqlfluff/sqlfluff/pull/8221) [@AndrewKurg](https://github.com/AndrewKurg)
* Impala: add support for VALUES aliases [#8185](https://github.com/sqlfluff/sqlfluff/pull/8185) [@strang3nt](https://github.com/strang3nt)
* feat(clickhouse): add support for ```TRUNCATE DATABASE``` [#8228](https://github.com/sqlfluff/sqlfluff/pull/8228) [@AndrewKurg](https://github.com/AndrewKurg)
* fix(dialects/postgres): parse MERGE ... WHEN NOT MATCHED BY SOURCE/TARGET [#8216](https://github.com/sqlfluff/sqlfluff/pull/8216) [@hdimer](https://github.com/hdimer)
* Postgres: stop LT01 spacing array types like `int []` [#8222](https://github.com/sqlfluff/sqlfluff/pull/8222) [@apoorva-01](https://github.com/apoorva-01)
* feat(postgres): support MERGE ... THEN DO NOTHING [#8223](https://github.com/sqlfluff/sqlfluff/pull/8223) [@mbsdeepak](https://github.com/mbsdeepak)
* fix(ci): collapse agent-scan into one pull_request_target workflow [#8217](https://github.com/sqlfluff/sqlfluff/pull/8217) [@keraion](https://github.com/keraion)
* Teradata: parse data type attributes ((NOT) CASESPECIFIC/CS, UPPERCASE) on expressions [#8124](https://github.com/sqlfluff/sqlfluff/pull/8124) [@adhavan18](https://github.com/adhavan18)
* Add a Python-vs-Rust parser/lexer parity test harness [#8198](https://github.com/sqlfluff/sqlfluff/pull/8198) [@rubytobi](https://github.com/rubytobi)
* Add GitHub Actions workflows for agent scan analysis and moderation [#8208](https://github.com/sqlfluff/sqlfluff/pull/8208) [@peterbud](https://github.com/peterbud)
* Fix Databricks materialized view expectation constraints [#8212](https://github.com/sqlfluff/sqlfluff/pull/8212) [@vetrovk](https://github.com/vetrovk)
* feat(clickhouse): add clickhouse specific truncate table grammar [#8210](https://github.com/sqlfluff/sqlfluff/pull/8210) [@AndrewKurg](https://github.com/AndrewKurg)
* Fix CI lint instability caused by upgrading to Ruff 0.16.0 in scheduled runs. [#8211](https://github.com/sqlfluff/sqlfluff/pull/8211) [@peterbud](https://github.com/peterbud)
* BigQuery: model pipe syntax as a postfix on selectables [#8195](https://github.com/sqlfluff/sqlfluff/pull/8195) [@ricardoalencar-pr](https://github.com/ricardoalencar-pr)
* perf(templater): skip Jinja machinery for template-free files [#8161](https://github.com/sqlfluff/sqlfluff/pull/8161) [@rubytobi](https://github.com/rubytobi)
* AM04: resolve each UNION branch's wildcard against its own branch [#8183](https://github.com/sqlfluff/sqlfluff/pull/8183) [@chuenchen309](https://github.com/chuenchen309)
* BigQuery: allow a pipe query after a WITH clause [#8191](https://github.com/sqlfluff/sqlfluff/pull/8191) [@ricardoalencar-pr](https://github.com/ricardoalencar-pr)
* Indent BigQuery pipe AGGREGATE and EXTEND clause lists [#8190](https://github.com/sqlfluff/sqlfluff/pull/8190) [@ricardoalencar-pr](https://github.com/ricardoalencar-pr)
* Fix ST07 pairing the wrong tables when a comma-join precedes USING [#8180](https://github.com/sqlfluff/sqlfluff/pull/8180) [@chuenchen309](https://github.com/chuenchen309)
* Guard BigQuery and ClickHouse explicit view column lists in ST06 [#8178](https://github.com/sqlfluff/sqlfluff/pull/8178) [@chuenchen309](https://github.com/chuenchen309)
* RF01: resolve UPDATE target alias nested in from_expression (MySQL) [#8176](https://github.com/sqlfluff/sqlfluff/pull/8176) [@vidigoat](https://github.com/vidigoat)
* Snowflake: parse scripting bind variables (:var) in expressions [#8163](https://github.com/sqlfluff/sqlfluff/pull/8163) [@adhavan18](https://github.com/adhavan18)
* Teradata: lex scientific-notation and leading-dot numeric literals [#8181](https://github.com/sqlfluff/sqlfluff/pull/8181) [@chuenchen309](https://github.com/chuenchen309)
* fix(oracle): allow trailing-dot numeric literals like 1. [#8155](https://github.com/sqlfluff/sqlfluff/pull/8155) [@Otto-Deviant1904](https://github.com/Otto-Deviant1904)
* fix(dialects/postgres): parse ORDER BY ... USING operator [#8182](https://github.com/sqlfluff/sqlfluff/pull/8182) [@chuenchen309](https://github.com/chuenchen309)
* MySQL: parse CONVERT(expr, type) and CONVERT(expr USING charset) [#8177](https://github.com/sqlfluff/sqlfluff/pull/8177) [@chuenchen309](https://github.com/chuenchen309)
* MariaDB: support IF [NOT] EXISTS on ALTER TABLE index and constraint clauses [#8174](https://github.com/sqlfluff/sqlfluff/pull/8174) [@mrsinham](https://github.com/mrsinham)
* Leave the jinja context out of config path resolution [#8173](https://github.com/sqlfluff/sqlfluff/pull/8173) [@chuenchen309](https://github.com/chuenchen309)
* Fix IndexError on a two-character inline config value ending in a colon [#8170](https://github.com/sqlfluff/sqlfluff/pull/8170) [@chuenchen309](https://github.com/chuenchen309)
* fix(config): validate render_variant_limit and runaway_limit [#8152](https://github.com/sqlfluff/sqlfluff/pull/8152) [@anxkhn](https://github.com/anxkhn)
* fix(rust): match Python's repr()-quoted, truncated unlexable-error text in the Rust lexer [#8147](https://github.com/sqlfluff/sqlfluff/pull/8147) [@rubytobi](https://github.com/rubytobi)
* fix(convention): make CV07's fix order deterministic [#8144](https://github.com/sqlfluff/sqlfluff/pull/8144) [@keraion](https://github.com/keraion)
* Don't hoist a subquery correlated in a later set expression branch [#8169](https://github.com/sqlfluff/sqlfluff/pull/8169) [@chuenchen309](https://github.com/chuenchen309)
* Leave a schema-qualified NVL/IFNULL alone [#8172](https://github.com/sqlfluff/sqlfluff/pull/8172) [@chuenchen309](https://github.com/chuenchen309)
* fix(docs): read stable_version as a nested pyproject key [#8150](https://github.com/sqlfluff/sqlfluff/pull/8150) [@anxkhn](https://github.com/anxkhn)
* docs: update dialect contributing guide to current grammar API [#8151](https://github.com/sqlfluff/sqlfluff/pull/8151) [@anxkhn](https://github.com/anxkhn)
* fix(parser): stop genexpr/comprehension recursion from halving safe parse-tree depth [#8148](https://github.com/sqlfluff/sqlfluff/pull/8148) [@rubytobi](https://github.com/rubytobi)
* Fix CV12 false positive on NATURAL JOIN [#8165](https://github.com/sqlfluff/sqlfluff/pull/8165) [@chuenchen309](https://github.com/chuenchen309)
* Added support for * EXCEPT (col1, col2) in MERGE statement for SparkSQL [#8154](https://github.com/sqlfluff/sqlfluff/pull/8154) [@timothyvries](https://github.com/timothyvries)
* Add rule RF07 to flag window-clause references that shadow a select alias [#8153](https://github.com/sqlfluff/sqlfluff/pull/8153) [@Booyaka101](https://github.com/Booyaka101)
* Fix clippy failures blocking main CI [#8160](https://github.com/sqlfluff/sqlfluff/pull/8160) [@rubytobi](https://github.com/rubytobi)
* Enforce clean clippy in CI and remove dead code across the Rust workspace [#8098](https://github.com/sqlfluff/sqlfluff/pull/8098) [@rubytobi](https://github.com/rubytobi)
* fix(rust): key the TemplatedFile conversion cache by object identity [#8143](https://github.com/sqlfluff/sqlfluff/pull/8143) [@keraion](https://github.com/keraion)
* fix(convention): build CV11 replacements parse-shaped [#8142](https://github.com/sqlfluff/sqlfluff/pull/8142) [@keraion](https://github.com/keraion)
* perf: lazy SegmentCloneMap in ST05 — clone only when a subquery is rewritten [#8141](https://github.com/sqlfluff/sqlfluff/pull/8141) [@keraion](https://github.com/keraion)
* refactor(rules): façade-safe segment checks — is_type over isinstance, uuid over id() [#8140](https://github.com/sqlfluff/sqlfluff/pull/8140) [@keraion](https://github.com/keraion)
* fix(rust): bare-class grammars consume matching tokens unchanged [#8138](https://github.com/sqlfluff/sqlfluff/pull/8138) [@keraion](https://github.com/keraion)
* Rename Rust skip-backward-to-code helpers to match Python [#8149](https://github.com/sqlfluff/sqlfluff/pull/8149) [@apoorva-01](https://github.com/apoorva-01)
* feat(rust): port CP03 and CP04 to Rust-native detection [#8069](https://github.com/sqlfluff/sqlfluff/pull/8069) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Add opt-in T-SQL rule to prefer `AS` aliasing over `alias = expression` [#8085](https://github.com/sqlfluff/sqlfluff/pull/8085) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* fix(core): re-parent provided children in `BaseSegment.copy` [#8109](https://github.com/sqlfluff/sqlfluff/pull/8109) [@keraion](https://github.com/keraion)
* fix(config): coerce quoted allow_implicit_indents deprecation value [#8135](https://github.com/sqlfluff/sqlfluff/pull/8135) [@anxkhn](https://github.com/anxkhn)
* Oracle: parse XMLATTRIBUTES alias list in XMLELEMENT [#8113](https://github.com/sqlfluff/sqlfluff/pull/8113) [@apoorva-01](https://github.com/apoorva-01)
* MySQL: don't flag index prefix length with LT01 [#8128](https://github.com/sqlfluff/sqlfluff/pull/8128) [@apoorva-01](https://github.com/apoorva-01)
* docs: fix developing-rules guide to document crawl_behaviour, not removed fields [#8137](https://github.com/sqlfluff/sqlfluff/pull/8137) [@anxkhn](https://github.com/anxkhn)
* Fix nested bracket-type mismatch recovering instead of raising, matching Python's resolve_bracket [#8120](https://github.com/sqlfluff/sqlfluff/pull/8120) [@rubytobi](https://github.com/rubytobi)
* docs(reflow): fix ReflowSequence.respace filter value in docstring [#8136](https://github.com/sqlfluff/sqlfluff/pull/8136) [@anxkhn](https://github.com/anxkhn)
* fix(rust): drop Indent/Dedent that are direct children of Bracketed [#8108](https://github.com/sqlfluff/sqlfluff/pull/8108) [@keraion](https://github.com/keraion)
* fix(core): remove orphaned temp file when safe file replace fails [#8134](https://github.com/sqlfluff/sqlfluff/pull/8134) [@anxkhn](https://github.com/anxkhn)
* Teradata: make OVERLAPS an infix comparison operator [#8123](https://github.com/sqlfluff/sqlfluff/pull/8123) [@apoorva-01](https://github.com/apoorva-01)
* feat(mysql): support GROUP BY ... WITH ROLLUP (supersedes #8066, indent-safe) [#8130](https://github.com/sqlfluff/sqlfluff/pull/8130) [@Synvoya](https://github.com/Synvoya)
* Fix unclosed GREEDY-mode bracket recovering instead of raising [#8121](https://github.com/sqlfluff/sqlfluff/pull/8121) [@rubytobi](https://github.com/rubytobi)
* Fix isinstance-preserved token type dropped by RustParser.parse() [#8122](https://github.com/sqlfluff/sqlfluff/pull/8122) [@rubytobi](https://github.com/rubytobi)
* fix: RF02 should not flag BigQuery whole-row table references [#8133](https://github.com/sqlfluff/sqlfluff/pull/8133) [@mvanhorn](https://github.com/mvanhorn)
* Postgres: stop LT01 splitting psql variables like :status [#8131](https://github.com/sqlfluff/sqlfluff/pull/8131) [@Rishi943](https://github.com/Rishi943)
* RF03: treat Athena as a struct dialect [#8132](https://github.com/sqlfluff/sqlfluff/pull/8132) [@Rishi943](https://github.com/Rishi943)
* Athena: accept ARRAY(type) as well as ARRAY<type> [#8127](https://github.com/sqlfluff/sqlfluff/pull/8127) [@apoorva-01](https://github.com/apoorva-01)
* Fix mismatched bracket type giving generic error only [#8119](https://github.com/sqlfluff/sqlfluff/pull/8119) [@rubytobi](https://github.com/rubytobi)
* Fix Bracketed GREEDY mode absorbing trailing trivia into unparsable segment [#8118](https://github.com/sqlfluff/sqlfluff/pull/8118) [@rubytobi](https://github.com/rubytobi)
* Fix/greedy match stray closing bracket [#8117](https://github.com/sqlfluff/sqlfluff/pull/8117) [@rubytobi](https://github.com/rubytobi)
* Read Jinja macro files with the configured encoding (#6633) [#8103](https://github.com/sqlfluff/sqlfluff/pull/8103) [@apoorvdarshan](https://github.com/apoorvdarshan)
* fix GREEDY sequence partial-match failure dropping matched children [#8116](https://github.com/sqlfluff/sqlfluff/pull/8116) [@rubytobi](https://github.com/rubytobi)
* fix(sqlite): parse CTE materialization hints [#8126](https://github.com/sqlfluff/sqlfluff/pull/8126) [@karimudev](https://github.com/karimudev)
* ClickHouse: parse GROUP BY WITH ROLLUP / CUBE / TOTALS (#8037) [#8101](https://github.com/sqlfluff/sqlfluff/pull/8101) [@apoorvdarshan](https://github.com/apoorvdarshan)
* fix(rust): honor RegexParser ignore_case [#8107](https://github.com/sqlfluff/sqlfluff/pull/8107) [@keraion](https://github.com/keraion)
* ClickHouse: parse multi-column LIMIT n BY a, b (#8030) [#8105](https://github.com/sqlfluff/sqlfluff/pull/8105) [@apoorvdarshan](https://github.com/apoorvdarshan)
* ClickHouse: parse ORDER BY / LIMIT / SETTINGS on non-final union members (#8031) [#8100](https://github.com/sqlfluff/sqlfluff/pull/8100) [@apoorvdarshan](https://github.com/apoorvdarshan)
* Don't strip newlines that sit directly before a comment [#8057](https://github.com/sqlfluff/sqlfluff/pull/8057) [@CodeBlackwell](https://github.com/CodeBlackwell)
* perf(linter): dedupe source patches with a set, not a list [#8084](https://github.com/sqlfluff/sqlfluff/pull/8084) [@anxkhn](https://github.com/anxkhn)
* [databricks]: support bare Databricks notebook magic cells [#8011](https://github.com/sqlfluff/sqlfluff/pull/8011) [@peterbud](https://github.com/peterbud)
* Add regression tests for Lexer and Parser divergences [#8106](https://github.com/sqlfluff/sqlfluff/pull/8106) [@rubytobi](https://github.com/rubytobi)
* Oracle: parse FOR UPDATE ... NOWAIT / WAIT n / SKIP LOCKED (#8097) [#8099](https://github.com/sqlfluff/sqlfluff/pull/8099) [@apoorvdarshan](https://github.com/apoorvdarshan)
* Parse Oracle function RETURN with %type and %rowtype [#8090](https://github.com/sqlfluff/sqlfluff/pull/8090) [@apoorva-01](https://github.com/apoorva-01)
* fix(clickhouse): parse tuple element access on any expression [#8062](https://github.com/sqlfluff/sqlfluff/pull/8062) [@Sanjays2402](https://github.com/Sanjays2402)
* Stop LT01 spacing Oracle %type/%rowtype like modulo [#8096](https://github.com/sqlfluff/sqlfluff/pull/8096) [@apoorva-01](https://github.com/apoorva-01)
* TSQL: restore normalization kwargs on the patched single_quote lexer (RF05 false positive on quoted aliases) [#8088](https://github.com/sqlfluff/sqlfluff/pull/8088) [@Pawansingh3889](https://github.com/Pawansingh3889)
* clickhouse: parse ORDER BY ... WITH FILL ... INTERPOLATE (#8029) [#8065](https://github.com/sqlfluff/sqlfluff/pull/8065) [@apoorvdarshan](https://github.com/apoorvdarshan)
* perf: bypass __setattr__ in RawSegment.__init__ via direct __dict__ writes [#8093](https://github.com/sqlfluff/sqlfluff/pull/8093) [@rubytobi](https://github.com/rubytobi)
* perf: remove duplicate cache invalidation in `BaseSegment.__init__` [#8091](https://github.com/sqlfluff/sqlfluff/pull/8091) [@rubytobi](https://github.com/rubytobi)
* perf: avoid quadratic tuple concatenation when applying match results [#8089](https://github.com/sqlfluff/sqlfluff/pull/8089) [@rubytobi](https://github.com/rubytobi)
* fix: raise SQLFluffUserError for invalid rule config option values [#8095](https://github.com/sqlfluff/sqlfluff/pull/8095) [@anxkhn](https://github.com/anxkhn)
* docs: fix BaseGrammar.copy terminators arg reference [#8094](https://github.com/sqlfluff/sqlfluff/pull/8094) [@anxkhn](https://github.com/anxkhn)
* docs(cli): correct fix --quiet help note about --force [#8083](https://github.com/sqlfluff/sqlfluff/pull/8083) [@anxkhn](https://github.com/anxkhn)
* docs(parser): correct min_delimiters type and default in Delimited docstring [#8082](https://github.com/sqlfluff/sqlfluff/pull/8082) [@anxkhn](https://github.com/anxkhn)
* fix(sparksql): treat LEFT/RIGHT as non-reserved so they can be lambda variables [#8050](https://github.com/sqlfluff/sqlfluff/pull/8050) [@anxkhn](https://github.com/anxkhn)
* Fix Oracle SQLPlus SET SCAN parsing [#8081](https://github.com/sqlfluff/sqlfluff/pull/8081) [@vetrovk](https://github.com/vetrovk)
* perf(python): avoid deep-copying dialect_obj/templater_obj in FluffConfig.copy [#8079](https://github.com/sqlfluff/sqlfluff/pull/8079) [@rubytobi](https://github.com/rubytobi)
* perf(rust): compare Arc<TemplatedFile> by pointer instead of by value in PositionMarker merge [#8078](https://github.com/sqlfluff/sqlfluff/pull/8078) [@rubytobi](https://github.com/rubytobi)
* Parse Oracle ALTER TABLE ADD with bracketed constraints [#8076](https://github.com/sqlfluff/sqlfluff/pull/8076) [@apoorva-01](https://github.com/apoorva-01)
* Parse Oracle FOR loop ranges with function-call bounds [#8077](https://github.com/sqlfluff/sqlfluff/pull/8077) [@apoorva-01](https://github.com/apoorva-01)
* Parse Oracle SQL*Plus ACCEPT and REMARK commands [#8067](https://github.com/sqlfluff/sqlfluff/pull/8067) [@vetrovk](https://github.com/vetrovk)
* [codex] Parse SparkSQL SET literal lists [#8052](https://github.com/sqlfluff/sqlfluff/pull/8052) [@EltonChang1](https://github.com/EltonChang1)
* Fix LT07 non-idempotent fix for CTE brackets that become multi-line [#8068](https://github.com/sqlfluff/sqlfluff/pull/8068) [@gaoflow](https://github.com/gaoflow)
* fix(postgres): parse COPY ... FROM STDIN inline data blocks [#8059](https://github.com/sqlfluff/sqlfluff/pull/8059) [@truffle-dev](https://github.com/truffle-dev)
* Parse ClickHouse parametrized JSON type arguments [#8053](https://github.com/sqlfluff/sqlfluff/pull/8053) [@billykern](https://github.com/billykern)
* spike(rust): Rust-native lint rule detection (CP01 proof-of-concept) [#7984](https://github.com/sqlfluff/sqlfluff/pull/7984) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Support WITH TAG clause in Snowflake CREATE TASK [#8061](https://github.com/sqlfluff/sqlfluff/pull/8061) [@apoorvdarshan](https://github.com/apoorvdarshan)
* Fix ClickHouse double equals parsing [#8045](https://github.com/sqlfluff/sqlfluff/pull/8045) [@ishaanlabs-gg](https://github.com/ishaanlabs-gg)
* fix(postgres): parse psql variable placeholders as COPY targets [#8027](https://github.com/sqlfluff/sqlfluff/pull/8027) [@truffle-dev](https://github.com/truffle-dev)
* docs(dbt): recommend explicit utf-8 encoding [#8041](https://github.com/sqlfluff/sqlfluff/pull/8041) [@ishaanlabs-gg](https://github.com/ishaanlabs-gg)
* Split PG01 foreign key NOT VALID check [#7967](https://github.com/sqlfluff/sqlfluff/pull/7967) [@cyphercodes](https://github.com/cyphercodes)
* fix(snowflake): parse SYSTEM function expressions [#8040](https://github.com/sqlfluff/sqlfluff/pull/8040) [@ishaanlabs-gg](https://github.com/ishaanlabs-gg)
* Dialect/Snowflake: support dbt projects and dcm projects [#8039](https://github.com/sqlfluff/sqlfluff/pull/8039) [@evgf](https://github.com/evgf)
* fix(rust): correct subquery/SELECT parse via GREEDY-family cache skip [#8026](https://github.com/sqlfluff/sqlfluff/pull/8026) [@keraion](https://github.com/keraion)
* fix(mysql): parse JSON_VALUE RETURNING type with CHARACTER SET [#8028](https://github.com/sqlfluff/sqlfluff/pull/8028) [@anxkhn](https://github.com/anxkhn)
* fix(mysql): parse JSON_TABLE COLUMNS as identifiers not references [#8025](https://github.com/sqlfluff/sqlfluff/pull/8025) [@truffle-dev](https://github.com/truffle-dev)
* perf(rust): share class_types as a per-kind Arc instead of per-token HashSet [#8022](https://github.com/sqlfluff/sqlfluff/pull/8022) [@keraion](https://github.com/keraion)
* fix(teradata): parse BTEQ FILE= command arguments [#8023](https://github.com/sqlfluff/sqlfluff/pull/8023) [@anxkhn](https://github.com/anxkhn)
* perf(rust): memoize Ref child-grammar resolution (~22% faster parsing) [#8024](https://github.com/sqlfluff/sqlfluff/pull/8024) [@keraion](https://github.com/keraion)
* perf(rust): borrow static Token strings as Cow<'static, str> [#8021](https://github.com/sqlfluff/sqlfluff/pull/8021) [@keraion](https://github.com/keraion)
* Fix RF02 false positive on table alias inside a query hint [#8018](https://github.com/sqlfluff/sqlfluff/pull/8018) [@truffle-dev](https://github.com/truffle-dev)
* perf(rust): borrow static segment type/class strings into the Node + arena tree [#8020](https://github.com/sqlfluff/sqlfluff/pull/8020) [@keraion](https://github.com/keraion)
* perf(rust): compute raw_normalized lazily with cached regex compilation [#8019](https://github.com/sqlfluff/sqlfluff/pull/8019) [@keraion](https://github.com/keraion)
* perf(rust): replace HashMap results store with single Option slot in parse frame stack [#8017](https://github.com/sqlfluff/sqlfluff/pull/8017) [@rubytobi](https://github.com/rubytobi)
* Parse ClickHouse C-style ternary conditional operator [#8016](https://github.com/sqlfluff/sqlfluff/pull/8016) [@truffle-dev](https://github.com/truffle-dev)
* refactor(rust): encapsulate raw/raw_upper in RawString to enforce invariant [#8009](https://github.com/sqlfluff/sqlfluff/pull/8009) [@rubytobi](https://github.com/rubytobi)
* fix: preserve Oracle execute file at-sign spacing [#8015](https://github.com/sqlfluff/sqlfluff/pull/8015) [@ekkoitac](https://github.com/ekkoitac)
* fix(oracle): parse INTERVAL data types in CAST expressions [#8014](https://github.com/sqlfluff/sqlfluff/pull/8014) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* [Oracle] Parse `TIMESTAMP WITH LOCAL TIME ZONE` in `CAST(...)` [#8012](https://github.com/sqlfluff/sqlfluff/pull/8012) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* fix(rust): match Python's bracket-nesting depth in Anything grammars [#8013](https://github.com/sqlfluff/sqlfluff/pull/8013) [@keraion](https://github.com/keraion)
* perf(rust): fused RsMatchResult->BaseSegment builder (native AST, gated) [#7983](https://github.com/sqlfluff/sqlfluff/pull/7983) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Fix RF03 false positive on whole-row references (e.g. postgres `->>`) [#7921](https://github.com/sqlfluff/sqlfluff/pull/7921) [@Labib-Bin-Salam](https://github.com/Labib-Bin-Salam)
* Fix RF02 false positive on SELECT * EXCEPT (...) columns [#7999](https://github.com/sqlfluff/sqlfluff/pull/7999) [@arpitjain099](https://github.com/arpitjain099)
* fix(rust): Make Parser metrics accessible again [#8006](https://github.com/sqlfluff/sqlfluff/pull/8006) [@keraion](https://github.com/keraion)
* perf(rust): replace Vec/String frame fields with SmallVec and static str [#8002](https://github.com/sqlfluff/sqlfluff/pull/8002) [@rubytobi](https://github.com/rubytobi)
* feat(rust): id-addressable arena tree (RsTree/RsHandle) substrate [#7986](https://github.com/sqlfluff/sqlfluff/pull/7986) [@keraion](https://github.com/keraion)
* perf(rust): remove RefCell wrappers from parser caches [#8004](https://github.com/sqlfluff/sqlfluff/pull/8004) [@rubytobi](https://github.com/rubytobi)
* perf(rust): precompute raw_upper on token construction [#7991](https://github.com/sqlfluff/sqlfluff/pull/7991) [@rubytobi](https://github.com/rubytobi)
* perf: replace per-token uuid4 with a tagged monotonic counter (Python + Rust) [#7997](https://github.com/sqlfluff/sqlfluff/pull/7997) [@keraion](https://github.com/keraion)
* fix(rust): match Python leaf segment types for TypedParser and Anything brackets [#8001](https://github.com/sqlfluff/sqlfluff/pull/8001) [@keraion](https://github.com/keraion)
* fix(rust): flatten only raw-segment wrappers in `Node::to_tuple` [#8000](https://github.com/sqlfluff/sqlfluff/pull/8000) [@keraion](https://github.com/keraion)
* fix(rust): correct aux_end so node class_types aren't truncated [#7985](https://github.com/sqlfluff/sqlfluff/pull/7985) [@WittierDinosaur](https://github.com/WittierDinosaur)
* fix(oracle): parse PIVOT/UNPIVOT with WHERE or num label (#7973) [#7974](https://github.com/sqlfluff/sqlfluff/pull/7974) [@GHRF](https://github.com/GHRF)
* perf(rust): defer RawSegment.representation to cached_property and replace uuid4 with os.urandom [#7988](https://github.com/sqlfluff/sqlfluff/pull/7988) [@rubytobi](https://github.com/rubytobi)
* perf(rust): fix O(n²) validation in map_template_slices [#7995](https://github.com/sqlfluff/sqlfluff/pull/7995) [@rubytobi](https://github.com/rubytobi)
* perf(rust): eliminate dummy `Arc<MatchResult>` sentinel in `RefState` [#7996](https://github.com/sqlfluff/sqlfluff/pull/7996) [@rubytobi](https://github.com/rubytobi)
* Parse Databricks view comments as comment clauses [#7993](https://github.com/sqlfluff/sqlfluff/pull/7993) [@vetrovk](https://github.com/vetrovk)
* perf(python): guard linter stringify calls behind isEnabledFor [#7989](https://github.com/sqlfluff/sqlfluff/pull/7989) [@rubytobi](https://github.com/rubytobi)
* perf(rust): wrap cached RegexMode entries in Arc to avoid cloning on cache hit [#7990](https://github.com/sqlfluff/sqlfluff/pull/7990) [@rubytobi](https://github.com/rubytobi)
* fix: don't crash when a directory named .sqlfluff exists (#6617) [#7975](https://github.com/sqlfluff/sqlfluff/pull/7975) [@Shevilll](https://github.com/Shevilll)
* Support T-SQL ALTER CREDENTIAL and ALTER/DROP DATABASE SCOPED CREDENTIAL [#7970](https://github.com/sqlfluff/sqlfluff/pull/7970) [@Pawansingh3889](https://github.com/Pawansingh3889)
* perf(rust): add per-stage profiling to the Rust parse path [#7982](https://github.com/sqlfluff/sqlfluff/pull/7982) [@WittierDinosaur](https://github.com/WittierDinosaur)
* fix: allow EXTENDED as identifier in Athena SELECT/CTE [#7977](https://github.com/sqlfluff/sqlfluff/pull/7977) [@Jyriu](https://github.com/Jyriu)
* rust: move parser metrics into its own struct [#7981](https://github.com/sqlfluff/sqlfluff/pull/7981) [@keraion](https://github.com/keraion)
* rust: Fix Bracketed `allow_gaps=false` STRICT to match Python [#7979](https://github.com/sqlfluff/sqlfluff/pull/7979) [@keraion](https://github.com/keraion)
* docs: refresh sqlfluffrs AGENTS.md for the multi-crate workspace [#7980](https://github.com/sqlfluff/sqlfluff/pull/7980) [@WittierDinosaur](https://github.com/WittierDinosaur)
* refactor/docs: FrameContext/phase + Engine docs [#7978](https://github.com/sqlfluff/sqlfluff/pull/7978) [@keraion](https://github.com/keraion)
* perf: cache terminator match results in greedy_match_table_driven [#7925](https://github.com/sqlfluff/sqlfluff/pull/7925) [@rubytobi](https://github.com/rubytobi)
* reflow: Support strict fixes; LT03 add pipe operator [#7966](https://github.com/sqlfluff/sqlfluff/pull/7966) [@keraion](https://github.com/keraion)
* sparksql: Add iceberg merge support [#7968](https://github.com/sqlfluff/sqlfluff/pull/7968) [@keraion](https://github.com/keraion)
* fix(oracle): support DEFAULT keyword in pragma restrict_references (fixes #7957) [#7965](https://github.com/sqlfluff/sqlfluff/pull/7965) [@gaoflow](https://github.com/gaoflow)
* refactor: extract reference/alias segment methods into dialect-dispatched free functions [#7962](https://github.com/sqlfluff/sqlfluff/pull/7962) [@keraion](https://github.com/keraion)
* perf: replace inline OneOf terminator check with is_terminated_table_driven [#7924](https://github.com/sqlfluff/sqlfluff/pull/7924) [@rubytobi](https://github.com/rubytobi)
* perf: setup TPC benchmarks and collect initial numbers [#7923](https://github.com/sqlfluff/sqlfluff/pull/7923) [@rubytobi](https://github.com/rubytobi)
* Don't flag required alias on T-SQL table-valued XML methods (AL05) [#7955](https://github.com/sqlfluff/sqlfluff/pull/7955) [@gaoflow](https://github.com/gaoflow)
* chore: bump dependency click<8.5.0 [#7961](https://github.com/sqlfluff/sqlfluff/pull/7961) [@keraion](https://github.com/keraion)
* rust: Don't strip debuginfo on bench for flamegraph [#7963](https://github.com/sqlfluff/sqlfluff/pull/7963) [@keraion](https://github.com/keraion)
* Added support for INSERT ... BY NAME for SparkSQL [#7959](https://github.com/sqlfluff/sqlfluff/pull/7959) [@timothyvries](https://github.com/timothyvries)
* [oracle] Parse legacy `(+)` joins against literals without LT02 false positives [#7953](https://github.com/sqlfluff/sqlfluff/pull/7953) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* fix: AL05 false positive on whole-row alias references (postgres) [#7906](https://github.com/sqlfluff/sqlfluff/pull/7906) [@Bortlesboat](https://github.com/Bortlesboat)
* ci: Add Rust fmt/clippy/unit-test job for sqlfluffrs [#7942](https://github.com/sqlfluff/sqlfluff/pull/7942) [@keraion](https://github.com/keraion)
* Support Oracle slash batch delimiter after views [#7945](https://github.com/sqlfluff/sqlfluff/pull/7945) [@koriyoshi2041](https://github.com/koriyoshi2041)
* Support Oracle KEEP (DENSE_RANK ... FIRST/LAST ... ) syntax [#7950](https://github.com/sqlfluff/sqlfluff/pull/7950) [@GHRF](https://github.com/GHRF)
* Allow Snowflake UNPIVOT as an identifier [#7946](https://github.com/sqlfluff/sqlfluff/pull/7946) [@koriyoshi2041](https://github.com/koriyoshi2041)
* chore(rust): bump pyo3 to 0.29.0 [#7954](https://github.com/sqlfluff/sqlfluff/pull/7954) [@keraion](https://github.com/keraion)
* databricks: Fix foreign key ON DELETE/ON UPDATE action ordering [#7952](https://github.com/sqlfluff/sqlfluff/pull/7952) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Support Databricks infix collation [#7943](https://github.com/sqlfluff/sqlfluff/pull/7943) [@koriyoshi2041](https://github.com/koriyoshi2041)
* Support Databricks TEMP VIEW [#7951](https://github.com/sqlfluff/sqlfluff/pull/7951) [@koriyoshi2041](https://github.com/koriyoshi2041)
* Support Oracle LANGUAGE JAVA NAME function clauses [#7944](https://github.com/sqlfluff/sqlfluff/pull/7944) [@vetrovk](https://github.com/vetrovk)
* Support Databricks ?:: try_cast operator [#7927](https://github.com/sqlfluff/sqlfluff/pull/7927) [@Booyaka101](https://github.com/Booyaka101)
* refactor(rust): Drop unused `transparent_positions` frame field [#7936](https://github.com/sqlfluff/sqlfluff/pull/7936) [@keraion](https://github.com/keraion)
* codegen: Error on missing grammar handlers at build time [#7935](https://github.com/sqlfluff/sqlfluff/pull/7935) [@keraion](https://github.com/keraion)
* fix(rust): Update stale GrammarTables::new test calls [#7934](https://github.com/sqlfluff/sqlfluff/pull/7934) [@keraion](https://github.com/keraion)
* fix(LT02): indent oscillation for loop-conditional trailing commas [#7928](https://github.com/sqlfluff/sqlfluff/pull/7928) [@keraion](https://github.com/keraion)
* Support for `DBT_ENGINE_` configs and additional `DBT_ENGINE_PROFILE` [#7907](https://github.com/sqlfluff/sqlfluff/pull/7907) [@yann1cks](https://github.com/yann1cks)
* parser: Increase default max_parse_depth to `600` [#7922](https://github.com/sqlfluff/sqlfluff/pull/7922) [@keraion](https://github.com/keraion)
* Support T-SQL CREATE CREDENTIAL [#7920](https://github.com/sqlfluff/sqlfluff/pull/7920) [@Booyaka101](https://github.com/Booyaka101)
* Fix LT13 autofix before empty-rendering dbt config blocks [#7901](https://github.com/sqlfluff/sqlfluff/pull/7901) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Fix Teradata date cast parsing [#7919](https://github.com/sqlfluff/sqlfluff/pull/7919) [@henyanagar](https://github.com/henyanagar)
* fix: ST10 false positive when RHS operand is part of a binary expression [#7918](https://github.com/sqlfluff/sqlfluff/pull/7918) [@Booyaka101](https://github.com/Booyaka101)
* Update so that sqlfluff can parse backquoted databricks function argu… [#7917](https://github.com/sqlfluff/sqlfluff/pull/7917) [@VictorAtIfInsurance](https://github.com/VictorAtIfInsurance)
* fix(rust): Bracket optimization shouldn't match non-code. [#7916](https://github.com/sqlfluff/sqlfluff/pull/7916) [@keraion](https://github.com/keraion)

## New Contributors

* [@henyanagar](https://github.com/henyanagar) made their first contribution in [#7919](https://github.com/sqlfluff/sqlfluff/pull/7919)
* [@yann1cks](https://github.com/yann1cks) made their first contribution in [#7907](https://github.com/sqlfluff/sqlfluff/pull/7907)
* [@vetrovk](https://github.com/vetrovk) made their first contribution in [#7944](https://github.com/sqlfluff/sqlfluff/pull/7944)
* [@GHRF](https://github.com/GHRF) made their first contribution in [#7950](https://github.com/sqlfluff/sqlfluff/pull/7950)
* [@Bortlesboat](https://github.com/Bortlesboat) made their first contribution in [#7906](https://github.com/sqlfluff/sqlfluff/pull/7906)
* [@timothyvries](https://github.com/timothyvries) made their first contribution in [#7959](https://github.com/sqlfluff/sqlfluff/pull/7959)
* [@gaoflow](https://github.com/gaoflow) made their first contribution in [#7955](https://github.com/sqlfluff/sqlfluff/pull/7955)
* [@Jyriu](https://github.com/Jyriu) made their first contribution in [#7977](https://github.com/sqlfluff/sqlfluff/pull/7977)
* [@Pawansingh3889](https://github.com/Pawansingh3889) made their first contribution in [#7970](https://github.com/sqlfluff/sqlfluff/pull/7970)
* [@Shevilll](https://github.com/Shevilll) made their first contribution in [#7975](https://github.com/sqlfluff/sqlfluff/pull/7975)
* [@arpitjain099](https://github.com/arpitjain099) made their first contribution in [#7999](https://github.com/sqlfluff/sqlfluff/pull/7999)
* [@Labib-Bin-Salam](https://github.com/Labib-Bin-Salam) made their first contribution in [#7921](https://github.com/sqlfluff/sqlfluff/pull/7921)
* [@ekkoitac](https://github.com/ekkoitac) made their first contribution in [#8015](https://github.com/sqlfluff/sqlfluff/pull/8015)
* [@truffle-dev](https://github.com/truffle-dev) made their first contribution in [#8016](https://github.com/sqlfluff/sqlfluff/pull/8016)
* [@anxkhn](https://github.com/anxkhn) made their first contribution in [#8023](https://github.com/sqlfluff/sqlfluff/pull/8023)
* [@evgf](https://github.com/evgf) made their first contribution in [#8039](https://github.com/sqlfluff/sqlfluff/pull/8039)
* [@ishaanlabs-gg](https://github.com/ishaanlabs-gg) made their first contribution in [#8040](https://github.com/sqlfluff/sqlfluff/pull/8040)
* [@apoorvdarshan](https://github.com/apoorvdarshan) made their first contribution in [#8061](https://github.com/sqlfluff/sqlfluff/pull/8061)
* [@billykern](https://github.com/billykern) made their first contribution in [#8053](https://github.com/sqlfluff/sqlfluff/pull/8053)
* [@EltonChang1](https://github.com/EltonChang1) made their first contribution in [#8052](https://github.com/sqlfluff/sqlfluff/pull/8052)
* [@apoorva-01](https://github.com/apoorva-01) made their first contribution in [#8077](https://github.com/sqlfluff/sqlfluff/pull/8077)
* [@Sanjays2402](https://github.com/Sanjays2402) made their first contribution in [#8062](https://github.com/sqlfluff/sqlfluff/pull/8062)
* [@CodeBlackwell](https://github.com/CodeBlackwell) made their first contribution in [#8057](https://github.com/sqlfluff/sqlfluff/pull/8057)
* [@karimudev](https://github.com/karimudev) made their first contribution in [#8126](https://github.com/sqlfluff/sqlfluff/pull/8126)
* [@Rishi943](https://github.com/Rishi943) made their first contribution in [#8132](https://github.com/sqlfluff/sqlfluff/pull/8132)
* [@mvanhorn](https://github.com/mvanhorn) made their first contribution in [#8133](https://github.com/sqlfluff/sqlfluff/pull/8133)
* [@Synvoya](https://github.com/Synvoya) made their first contribution in [#8130](https://github.com/sqlfluff/sqlfluff/pull/8130)
* [@chuenchen309](https://github.com/chuenchen309) made their first contribution in [#8165](https://github.com/sqlfluff/sqlfluff/pull/8165)
* [@mrsinham](https://github.com/mrsinham) made their first contribution in [#8174](https://github.com/sqlfluff/sqlfluff/pull/8174)
* [@Otto-Deviant1904](https://github.com/Otto-Deviant1904) made their first contribution in [#8155](https://github.com/sqlfluff/sqlfluff/pull/8155)
* [@adhavan18](https://github.com/adhavan18) made their first contribution in [#8163](https://github.com/sqlfluff/sqlfluff/pull/8163)
* [@vidigoat](https://github.com/vidigoat) made their first contribution in [#8176](https://github.com/sqlfluff/sqlfluff/pull/8176)
* [@ricardoalencar-pr](https://github.com/ricardoalencar-pr) made their first contribution in [#8190](https://github.com/sqlfluff/sqlfluff/pull/8190)
* [@AndrewKurg](https://github.com/AndrewKurg) made their first contribution in [#8210](https://github.com/sqlfluff/sqlfluff/pull/8210)
* [@mbsdeepak](https://github.com/mbsdeepak) made their first contribution in [#8223](https://github.com/sqlfluff/sqlfluff/pull/8223)
* [@hdimer](https://github.com/hdimer) made their first contribution in [#8216](https://github.com/sqlfluff/sqlfluff/pull/8216)
* [@strang3nt](https://github.com/strang3nt) made their first contribution in [#8185](https://github.com/sqlfluff/sqlfluff/pull/8185)
* [@tsedeus](https://github.com/tsedeus) made their first contribution in [#8197](https://github.com/sqlfluff/sqlfluff/pull/8197)
* [@felipeatom](https://github.com/felipeatom) made their first contribution in [#8233](https://github.com/sqlfluff/sqlfluff/pull/8233)
* [@rahul188](https://github.com/rahul188) made their first contribution in [#8193](https://github.com/sqlfluff/sqlfluff/pull/8193)
* [@davidpavlovschi](https://github.com/davidpavlovschi) made their first contribution in [#8245](https://github.com/sqlfluff/sqlfluff/pull/8245)
* [@dev-willbird1936](https://github.com/dev-willbird1936) made their first contribution in [#8202](https://github.com/sqlfluff/sqlfluff/pull/8202)
* [@subotac](https://github.com/subotac) made their first contribution in [#8252](https://github.com/sqlfluff/sqlfluff/pull/8252)
* [@TrapsterDK](https://github.com/TrapsterDK) made their first contribution in [#8258](https://github.com/sqlfluff/sqlfluff/pull/8258)
* [@devanshranjan10](https://github.com/devanshranjan10) made their first contribution in [#8255](https://github.com/sqlfluff/sqlfluff/pull/8255)
* [@JoeJoeflyn](https://github.com/JoeJoeflyn) made their first contribution in [#8274](https://github.com/sqlfluff/sqlfluff/pull/8274)
* [@KuttKatrea](https://github.com/KuttKatrea) made their first contribution in [#8269](https://github.com/sqlfluff/sqlfluff/pull/8269)

## [4.2.2] - 2026-06-04

## Highlights

This patch release brings a broad set of parser fixes and dialect enhancements
across T-SQL, PostgreSQL, MariaDB/MySQL, Snowflake, Athena, Materialize, and
other dialects. T-SQL receives several improvements around privileges, labels,
`DROP CREDENTIAL`, `DROP SEQUENCE IF EXISTS`, and reference handling for
`CONTAINSTABLE`, while MariaDB/MySQL support is expanded for trigger,
partitioning, system versioning, charset/collation, and `ALTER TABLE` syntax.

There are also rule and templater fixes, including a new Postgres-specific
`CV13` rule to prefer `CREATE INDEX CONCURRENTLY`, fewer `ST11` false positives
for `LEFT SEMI` and `LEFT ANTI` joins, and dbt templater support for the
`DBT_TARGET` and `DBT_TARGET_PATH` environment variables. Performance is also
improved by deferring parse-tree serialisation in logging calls.

Alongside the user-facing fixes, this release adds beta docs deployment,
versioned documentation publishing, and support for building multiple Docker
images. It also includes first-time contributions from **twelve** new
contributors. Thank you all for your contributions. 🏆

## What’s Changed

* Add beta docs deployment and versioned publishing [#7912](https://github.com/sqlfluff/sqlfluff/pull/7912) [@alanmcruickshank](https://github.com/alanmcruickshank)
* perf: defer parse-tree serialisation in logging calls [#7911](https://github.com/sqlfluff/sqlfluff/pull/7911) [@rubytobi](https://github.com/rubytobi)
* Fix typo: 'the the' -> 'the' in test comment [#7908](https://github.com/sqlfluff/sqlfluff/pull/7908) [@drori12](https://github.com/drori12)
* Support T-SQL DROP CREDENTIAL [#7904](https://github.com/sqlfluff/sqlfluff/pull/7904) [@koriyoshi2041](https://github.com/koriyoshi2041)
* fix(dbt-templater): honor DBT_TARGET / DBT_TARGET_PATH env vars [#7900](https://github.com/sqlfluff/sqlfluff/pull/7900) [@dtaniwaki](https://github.com/dtaniwaki)
* fix(mariadb): support CREATE OR REPLACE TRIGGER syntax [#7897](https://github.com/sqlfluff/sqlfluff/pull/7897) [@IdanGonen](https://github.com/IdanGonen)
* fix(postgres): parse \crosstabview after WITH compound statement (CTE) [#7895](https://github.com/sqlfluff/sqlfluff/pull/7895) [@IdanGonen](https://github.com/IdanGonen)
* Add support for various T-SQL privileges [#7894](https://github.com/sqlfluff/sqlfluff/pull/7894) [@grv87](https://github.com/grv87)
* fix(tsql): parse label following SELECT without semicolon [#7867](https://github.com/sqlfluff/sqlfluff/pull/7867) [@IdanGonen](https://github.com/IdanGonen)
* Add Rule CV13: CREATE INDEX should use CONCURRENTLY (Postgres) [#7832](https://github.com/sqlfluff/sqlfluff/pull/7832) [@OmerDital](https://github.com/OmerDital)
* Fix more duplicate-word typos in documentation [#7889](https://github.com/sqlfluff/sqlfluff/pull/7889) [@RonGamzu](https://github.com/RonGamzu)
* Fix Athena property name capitalisation [#7875](https://github.com/sqlfluff/sqlfluff/pull/7875) [@puneetdixit200](https://github.com/puneetdixit200)
* feat(mysql): add support for CURRENT_TIMESTAMP in ALTER TABLE statements [#7885](https://github.com/sqlfluff/sqlfluff/pull/7885) [@peterbud](https://github.com/peterbud)
* Fix duplicate-word typos in docstrings and documentation [#7888](https://github.com/sqlfluff/sqlfluff/pull/7888) [@RonGamzu](https://github.com/RonGamzu)
* fix(RF01): ignore T-SQL CONTAINSTABLE argument references [#7860](https://github.com/sqlfluff/sqlfluff/pull/7860) [@peterbud](https://github.com/peterbud)
* Fix ST11 false positives for LEFT SEMI and LEFT ANTI joins [#7887](https://github.com/sqlfluff/sqlfluff/pull/7887) [@cyphercodes](https://github.com/cyphercodes)
* Support MariaDB `ALTER TABLE ... ADD|DROP SYSTEM VERSIONING` [#7883](https://github.com/sqlfluff/sqlfluff/pull/7883) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* mysql/mariadb: Support ALTER/CREATE TABLE CHARSET/COLLATE DEFAULT [#7882](https://github.com/sqlfluff/sqlfluff/pull/7882) [@keraion](https://github.com/keraion)
* tsql: parse `DROP SEQUENCE IF EXISTS` [#7858](https://github.com/sqlfluff/sqlfluff/pull/7858) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Allow PostgreSQL `BEGIN ATOMIC` function bodies to parse `UNION ALL` [#7861](https://github.com/sqlfluff/sqlfluff/pull/7861) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* ci: build multiple docker images [#7872](https://github.com/sqlfluff/sqlfluff/pull/7872) [@keraion](https://github.com/keraion)
* build(docs): Deploy Docs CI with pnpm build approvals [#7874](https://github.com/sqlfluff/sqlfluff/pull/7874) [@peterbud](https://github.com/peterbud)
* Force color output when --color is requested [#7873](https://github.com/sqlfluff/sqlfluff/pull/7873) [@puneetdixit200](https://github.com/puneetdixit200)
* LT03: add :attached modifier for leading/trailing line_position [#7704](https://github.com/sqlfluff/sqlfluff/pull/7704) [@saulotoledo](https://github.com/saulotoledo)
* chore(docs): Update dependencies [#7865](https://github.com/sqlfluff/sqlfluff/pull/7865) [@peterbud](https://github.com/peterbud)
* fix(postgres): support bracketed arguments on user-defined types in casts [#7824](https://github.com/sqlfluff/sqlfluff/pull/7824) [@jonasboos](https://github.com/jonasboos)
* fix(mysql,mariadb): support VALUES IN with literals in PARTITION BY LIST [#7826](https://github.com/sqlfluff/sqlfluff/pull/7826) [@jonasboos](https://github.com/jonasboos)
* fix(materialize): support LIST type modifier in shorthand casts [#7829](https://github.com/sqlfluff/sqlfluff/pull/7829) [@jonasboos](https://github.com/jonasboos)
* fix: parse `table.*` in expressions as a wildcard identifier [#7845](https://github.com/sqlfluff/sqlfluff/pull/7845) [@mokashang](https://github.com/mokashang)
* fix(snowflake): support SELECT * ILIKE '<pattern>' syntax [#7866](https://github.com/sqlfluff/sqlfluff/pull/7866) [@pif](https://github.com/pif)
* Fix MySQL ALTER TABLE parsing with ALGORITHM and LOCK options [#7864](https://github.com/sqlfluff/sqlfluff/pull/7864) [@Vreyesm](https://github.com/Vreyesm)


## New Contributors
* [@Vreyesm](https://github.com/Vreyesm) made their first contribution in [#7864](https://github.com/sqlfluff/sqlfluff/pull/7864)
* [@pif](https://github.com/pif) made their first contribution in [#7866](https://github.com/sqlfluff/sqlfluff/pull/7866)
* [@mokashang](https://github.com/mokashang) made their first contribution in [#7845](https://github.com/sqlfluff/sqlfluff/pull/7845)
* [@puneetdixit200](https://github.com/puneetdixit200) made their first contribution in [#7873](https://github.com/sqlfluff/sqlfluff/pull/7873)
* [@cyphercodes](https://github.com/cyphercodes) made their first contribution in [#7887](https://github.com/sqlfluff/sqlfluff/pull/7887)
* [@RonGamzu](https://github.com/RonGamzu) made their first contribution in [#7888](https://github.com/sqlfluff/sqlfluff/pull/7888)
* [@OmerDital](https://github.com/OmerDital) made their first contribution in [#7832](https://github.com/sqlfluff/sqlfluff/pull/7832)
* [@IdanGonen](https://github.com/IdanGonen) made their first contribution in [#7867](https://github.com/sqlfluff/sqlfluff/pull/7867)
* [@dtaniwaki](https://github.com/dtaniwaki) made their first contribution in [#7900](https://github.com/sqlfluff/sqlfluff/pull/7900)
* [@koriyoshi2041](https://github.com/koriyoshi2041) made their first contribution in [#7904](https://github.com/sqlfluff/sqlfluff/pull/7904)
* [@drori12](https://github.com/drori12) made their first contribution in [#7908](https://github.com/sqlfluff/sqlfluff/pull/7908)
* [@rubytobi](https://github.com/rubytobi) made their first contribution in [#7911](https://github.com/sqlfluff/sqlfluff/pull/7911)

## [4.2.1] - 2026-05-14

## Highlights

This is a bugfix release primarily to change the configuration of how
rust wheels are distributed for sqlfluffrs. From this release onwards,
rust wheels use ABI3 so that a single wheel can be reused across multiple
python versions, and the number of platforms which we distribute pre-compiled
wheels for has been reduced. This is to ensure we remain with the storage
limits set by pypi.

In addition to this we see two TSQL fixes, including the first contribution
by [@simondennis9](https://github.com/simondennis9) to the project. Thanks
for your contributions! 🏆

## What’s Changed

* build(deps): bump axios from 1.13.6 to 1.16.1 in /docsv [#7846](https://github.com/sqlfluff/sqlfluff/pull/7846) [@[dependabot[bot]](https://github.com/apps/dependabot)](https://github.com/[dependabot[bot]](https://github.com/apps/dependabot))
* TSQL: enable parameters in CONTAINSTABLE [#7843](https://github.com/sqlfluff/sqlfluff/pull/7843) [@peterbud](https://github.com/peterbud)
* Cut back the rust wheels distributed and use ABI3 [#7844](https://github.com/sqlfluff/sqlfluff/pull/7844) [@alanmcruickshank](https://github.com/alanmcruickshank)
* fix(tsql): RuntimeError parsing grant alter/create statements [#7835](https://github.com/sqlfluff/sqlfluff/pull/7835) [@simondennis9](https://github.com/simondennis9)

## New Contributors

* [@simondennis9](https://github.com/simondennis9) made their first contribution in [#7835](https://github.com/sqlfluff/sqlfluff/pull/7835)

## [4.2.0] - 2026-05-13

## Highlights

This minor release contains four particular changes of note:

* The default `render_variant_limit` is now `5` instead of `1`, so SQLFluff may
  report new linting violations from templated branches that were previously not
  inspected in Jinja and dbt projects. Documentation for the feature is now also
  available in [Template Variant Rendering](docsv/configuration/templating/variants.md).
* This release drops support for Python 3.9, which [reached end of life](https://devguide.python.org/versions/)
  at the end of October 2025.
* Security improvements that protect against resource exhaustion through malicious queries
  by limiting total parsed nodes. Users can configure the new `max_parse_nodes`
  config setting to enable parsing of larger files in their project if necessary.
* A new `AL10` rule requires aliases on `FROM` subqueries, because omitting them
  causes parse errors in most major dialects.

Beyond that, there are parser improvements for T-SQL, PostgreSQL, Snowflake,
BigQuery, DuckDB, ClickHouse, Oracle, Hive/SparkSQL, Databricks, DB2, Athena,
Trino, MariaDB/MySQL, StarRocks, Teradata, and Greenplum. There are also rule
fixes for `ST06`, `ST11`, `LT02`, and `LT09`, better handling for placeholder
and dbt/Jinja rendering edge cases, and a new option to fail when files are
skipped for size.

This release also includes first-time contributions from **twenty** new
contributors. Thank you all for your contributions. 🏆

## What’s Changed

* fix(postgres): support CORRELATION in CREATE STATISTICS and IF EXISTS in ALTER STATISTICS [#7831](https://github.com/sqlfluff/sqlfluff/pull/7831) [@jonasboos](https://github.com/jonasboos)
* TSQL: allow set expressions in `DECLARE ... CURSOR FOR` [#7812](https://github.com/sqlfluff/sqlfluff/pull/7812) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* fix: Ensure `pool.join()` is called in ParallelRunner [#7686](https://github.com/sqlfluff/sqlfluff/pull/7686) [@peterbud](https://github.com/peterbud)
* fix(clickhouse): allow WHERE/PREWHERE after ARRAY JOIN [#7837](https://github.com/sqlfluff/sqlfluff/pull/7837) [@Cayan](https://github.com/Cayan)
* fix(postgres): parse \\crosstabview as query buffer terminator [#7833](https://github.com/sqlfluff/sqlfluff/pull/7833) [@SAY-5](https://github.com/SAY-5)
* Add max_parse_nodes parser limit [#7816](https://github.com/sqlfluff/sqlfluff/pull/7816) [@alanmcruickshank](https://github.com/alanmcruickshank)
* fix(athena): allow START as identifier (not reserved for SELECT) [#7834](https://github.com/sqlfluff/sqlfluff/pull/7834) [@SAY-5](https://github.com/SAY-5)
* TSQL: parse `ALTER TABLE ... ENABLE|DISABLE TRIGGER` [#7811](https://github.com/sqlfluff/sqlfluff/pull/7811) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Support Teradata CAST character set phrases [#7766](https://github.com/sqlfluff/sqlfluff/pull/7766) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Oracle: add support for MULTISET operators [#7711](https://github.com/sqlfluff/sqlfluff/pull/7711) [@saulotoledo](https://github.com/saulotoledo)
* TSQL: Parse issues DatatypeMethodSeg in TableRef and TableExp for Merge using [#7802](https://github.com/sqlfluff/sqlfluff/pull/7802) [@dpurfield](https://github.com/dpurfield)
* Enable multi-branch linting by default [#7808](https://github.com/sqlfluff/sqlfluff/pull/7808) [@alanmcruickshank](https://github.com/alanmcruickshank)
* fix(tsql): parse SET DATEFORMAT canonical Microsoft syntax [#7819](https://github.com/sqlfluff/sqlfluff/pull/7819) [@Booyaka101](https://github.com/Booyaka101)
* add regression test for issue 7543 [#7797](https://github.com/sqlfluff/sqlfluff/pull/7797) [@rotempasharel1](https://github.com/rotempasharel1)
* fix: prevent placeholder templater from suppressing lint violations [#7818](https://github.com/sqlfluff/sqlfluff/pull/7818) [@ben-duivenvoorden](https://github.com/ben-duivenvoorden)
* TSQL: Add CONTAINSTABLE support [#7814](https://github.com/sqlfluff/sqlfluff/pull/7814) [@peterbud](https://github.com/peterbud)
* fix(duckdb): tokenize != as a single token to avoid factorial collision [#7742](https://github.com/sqlfluff/sqlfluff/pull/7742) [@barry3406](https://github.com/barry3406)
* fix(tsql): allow Unicode letters in @parameter names [#7810](https://github.com/sqlfluff/sqlfluff/pull/7810) [@Booyaka101](https://github.com/Booyaka101)
* Drop support for python 3.9 [#7341](https://github.com/sqlfluff/sqlfluff/pull/7341) [@annebelleo](https://github.com/annebelleo)
* Add DB2 support for trailing read-only and isolation clauses on SELECT [#7768](https://github.com/sqlfluff/sqlfluff/pull/7768) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Handle shorthand-casted aggregates correctly in ST06 column ordering [#7792](https://github.com/sqlfluff/sqlfluff/pull/7792) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Hive: parse SET configs and `${...}` parameter references [#7767](https://github.com/sqlfluff/sqlfluff/pull/7767) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Preserve mocked dbt `var()` placeholders under Jinja subscripting [#7793](https://github.com/sqlfluff/sqlfluff/pull/7793) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* fix: ST11 false positive on struct/nested field access [#7795](https://github.com/sqlfluff/sqlfluff/pull/7795) [@sebastien-irco](https://github.com/sebastien-irco)
* Snowflake: support CREATE OR ALTER for FILE FORMAT, FUNCTION, PROCEDURE, EXTERNAL FUNCTION, AUTHENTICATION POLICY, TAG [#7799](https://github.com/sqlfluff/sqlfluff/pull/7799) [@stevebeck89](https://github.com/stevebeck89)
* Reject trailing commas after the final CTE in `WITH` clauses [#7761](https://github.com/sqlfluff/sqlfluff/pull/7761) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Support colon-delimited `json_object()` pairs in Trino and Athena [#7764](https://github.com/sqlfluff/sqlfluff/pull/7764) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* feat: Add BigLake syntax support for BigQuery dialect [#7794](https://github.com/sqlfluff/sqlfluff/pull/7794) [@sebastien-irco](https://github.com/sebastien-irco)
* Fix typo: remove duplicate 'the' in documentation [#7782](https://github.com/sqlfluff/sqlfluff/pull/7782) [@Jah-yee](https://github.com/Jah-yee)
* test: add LT02 autofix fixtures for MERGE INSERT VALUES indentation (ansi, bigquery, sparksql) [#7791](https://github.com/sqlfluff/sqlfluff/pull/7791) [@Scolliq](https://github.com/Scolliq)
* Rust: Fix sequence terminators [#7787](https://github.com/sqlfluff/sqlfluff/pull/7787) [@keraion](https://github.com/keraion)
* fix: Support compound statements in BigQuery WHILE body [#7789](https://github.com/sqlfluff/sqlfluff/pull/7789) [@sebastien-irco](https://github.com/sebastien-irco)
* feat: Support function calls in MERGE USING clause [#7788](https://github.com/sqlfluff/sqlfluff/pull/7788) [@sebastien-irco](https://github.com/sebastien-irco)
* build(deps): bump rustls-webpki from 0.103.10 to 0.103.13 in /sqlfluffrs [#7790](https://github.com/sqlfluff/sqlfluff/pull/7790) [@[dependabot[bot]](https://github.com/apps/dependabot)](https://github.com/[dependabot[bot]](https://github.com/apps/dependabot))
* fix(7784): create table clone statement grammar for databricks dialect [#7786](https://github.com/sqlfluff/sqlfluff/pull/7786) [@pgrz](https://github.com/pgrz)
* Relax ignore spec typing in discovery module [#7785](https://github.com/sqlfluff/sqlfluff/pull/7785) [@peterbud](https://github.com/peterbud)
* BigQuery: parse `OPTIONS` in `CREATE TABLE FUNCTION` [#7776](https://github.com/sqlfluff/sqlfluff/pull/7776) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Allow MariaDB/MySQL `FROM DUAL` to parse as a table reference [#7763](https://github.com/sqlfluff/sqlfluff/pull/7763) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Support lateral column alias expressions in ClickHouse, Databricks, and Redshift [#7760](https://github.com/sqlfluff/sqlfluff/pull/7760) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* fix(tsql): keep required OPENROWSET BULK aliases [#7781](https://github.com/sqlfluff/sqlfluff/pull/7781) [@cloudyun888](https://github.com/cloudyun888)
* feat: Add CREATE AGGREGATE FUNCTION support for BigQuery dialect [#7780](https://github.com/sqlfluff/sqlfluff/pull/7780) [@sebastien-irco](https://github.com/sebastien-irco)
* fix(postgres): preserve begin atomic body indentation [#7777](https://github.com/sqlfluff/sqlfluff/pull/7777) [@cloudyun888](https://github.com/cloudyun888)
* chore: make pytest as optional dependency [#7275](https://github.com/sqlfluff/sqlfluff/pull/7275) [@fatelei](https://github.com/fatelei)
* feat: Add option for non-zero exit on large_file_skip [#7731](https://github.com/sqlfluff/sqlfluff/pull/7731) [@zozo123](https://github.com/zozo123)
* fix: support trailing GROUPING SETS in Hive GROUP BY [#7651](https://github.com/sqlfluff/sqlfluff/pull/7651) [@saschabuehrle](https://github.com/saschabuehrle)
* Snowflake: parse `WITH TAG` on dynamic table columns without a data type [#7754](https://github.com/sqlfluff/sqlfluff/pull/7754) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Support `COLLATE` in Databricks CREATE TABLE column properties [#7749](https://github.com/sqlfluff/sqlfluff/pull/7749) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Fix unparsable Databricks/SparkSQL function parameters with function call DEFAULT values [#7721](https://github.com/sqlfluff/sqlfluff/pull/7721) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Support `CHECK/NOCHECK CONSTRAINT ALL` in T-SQL `ALTER TABLE` [#7748](https://github.com/sqlfluff/sqlfluff/pull/7748) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* fix(databricks): RF03 should not flag STRUCT function aliases [#7735](https://github.com/sqlfluff/sqlfluff/pull/7735) [@zozo123](https://github.com/zozo123)
* fix(LT09): Consistent single/multi target newline behavior [#7729](https://github.com/sqlfluff/sqlfluff/pull/7729) [@zozo123](https://github.com/zozo123)
* Snowflake: Support `UPDATE ALL BY NAME` syntax for `MERGE` [#7756](https://github.com/sqlfluff/sqlfluff/pull/7756) [@ninazacharia-toast](https://github.com/ninazacharia-toast)
* CI: add dhi.io login to workflow [#7757](https://github.com/sqlfluff/sqlfluff/pull/7757) [@keraion](https://github.com/keraion)
* feat: move to dhi image [#7752](https://github.com/sqlfluff/sqlfluff/pull/7752) [@hoodadt](https://github.com/hoodadt)
* fix: LT02 false positive when Jinja block contains same-line parentheses [#7744](https://github.com/sqlfluff/sqlfluff/pull/7744) [@galsakuri](https://github.com/galsakuri)
* build(deps): bump rand from 0.9.2 to 0.9.4 in /sqlfluffrs [#7750](https://github.com/sqlfluff/sqlfluff/pull/7750) [@[dependabot[bot]](https://github.com/apps/dependabot)](https://github.com/[dependabot[bot]](https://github.com/apps/dependabot))
* Add aliasing.required rule AL10: derived tables must have an alias [#7743](https://github.com/sqlfluff/sqlfluff/pull/7743) [@cherylschaefer](https://github.com/cherylschaefer)
* Snowflake: handle ADD SCORING PROFILE in CORTEX SEARCH + fix typo [#7647](https://github.com/sqlfluff/sqlfluff/pull/7647) [@jakadam2](https://github.com/jakadam2)
* refactor(oracle): Move keywords to separate file [#7726](https://github.com/sqlfluff/sqlfluff/pull/7726) [@zozo123](https://github.com/zozo123)
* fix(databricks): Allow _metadata column references [#7732](https://github.com/sqlfluff/sqlfluff/pull/7732) [@zozo123](https://github.com/zozo123)
* fix(LT02): Don't force FROM/VALUES separation when values are inline [#7738](https://github.com/sqlfluff/sqlfluff/pull/7738) [@zozo123](https://github.com/zozo123)
* fix(sparksql): Add regression tests for struct field access alignment (#6913) [#7728](https://github.com/sqlfluff/sqlfluff/pull/7728) [@zozo123](https://github.com/zozo123)
* fix: Apply warning-level fixes even when no errors present [#7727](https://github.com/sqlfluff/sqlfluff/pull/7727) [@zozo123](https://github.com/zozo123)
* MySQL: Add support for role GRANT and SET DEFAULT ROLE statements [#7720](https://github.com/sqlfluff/sqlfluff/pull/7720) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* fix(greenplum): Add support for CREATE/DROP EXTERNAL TABLE [#7725](https://github.com/sqlfluff/sqlfluff/pull/7725) [@zozo123](https://github.com/zozo123)
* fix(snowflake): Exclude NEXTVAL/CURRVAL sequences from references.from checks [#7724](https://github.com/sqlfluff/sqlfluff/pull/7724) [@zozo123](https://github.com/zozo123)
* feat(starrocks): Add support for ARRAY, MAP, and STRUCT types [#7717](https://github.com/sqlfluff/sqlfluff/pull/7717) [@zozo123](https://github.com/zozo123)
* fix(snowflake): Support multiple statements in EXCEPTION WHEN handlers [#7718](https://github.com/sqlfluff/sqlfluff/pull/7718) [@zozo123](https://github.com/zozo123)
* TSQL: Add support for ALTER DATABASE SCOPED CONFIGURATION statements [#7688](https://github.com/sqlfluff/sqlfluff/pull/7688) [@peterbud](https://github.com/peterbud)
* Support dotted option names in Postgres ALTER VIEW / ALTER MATERIALIZED VIEW [#7680](https://github.com/sqlfluff/sqlfluff/pull/7680) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Snowflake: parse structured OBJECT types in CAST and datatype contexts [#7681](https://github.com/sqlfluff/sqlfluff/pull/7681) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Allow SQLite FTS5 option assignments in CREATE VIRTUAL TABLE [#7683](https://github.com/sqlfluff/sqlfluff/pull/7683) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* TSQL:  use aggregate_order_by in WITHIN GROUP [#7687](https://github.com/sqlfluff/sqlfluff/pull/7687) [@peterbud](https://github.com/peterbud)
* docs: Enhance rule generation [#7707](https://github.com/sqlfluff/sqlfluff/pull/7707) [@peterbud](https://github.com/peterbud)
* T-SQL: parse ALTER / DROP FULLTEXT INDEX and improve CREATE [#7712](https://github.com/sqlfluff/sqlfluff/pull/7712) [@dreik](https://github.com/dreik)
* fix: align following line position handling [#7702](https://github.com/sqlfluff/sqlfluff/pull/7702) [@mauro-lanza](https://github.com/mauro-lanza)
* Oracle: prevent incorrect fix for bind and substitution variables [#7709](https://github.com/sqlfluff/sqlfluff/pull/7709) [@saulotoledo](https://github.com/saulotoledo)
* Oracle: add support for DROP USER CASCADE / DROP PROFILE / DROP CLUSTER [#7706](https://github.com/sqlfluff/sqlfluff/pull/7706) [@saulotoledo](https://github.com/saulotoledo)
* Oracle: add support for no-argument procedure calls [#7701](https://github.com/sqlfluff/sqlfluff/pull/7701) [@saulotoledo](https://github.com/saulotoledo)
* Support macros-calling-macros in jinja templater [#7685](https://github.com/sqlfluff/sqlfluff/pull/7685) [@mrichards42](https://github.com/mrichards42)
* fix: add --no-warn-unused-configs flag to mypyc commands in tox.ini [#7698](https://github.com/sqlfluff/sqlfluff/pull/7698) [@peterbud](https://github.com/peterbud)
* StarRocks: add LOAD LABEL and INSERT OVERWRITE WITH LABEL support [#7682](https://github.com/sqlfluff/sqlfluff/pull/7682) [@andystenhe](https://github.com/andystenhe)
* [codex] Fix DuckDB double-quoted struct keys [#7694](https://github.com/sqlfluff/sqlfluff/pull/7694) [@zozo123](https://github.com/zozo123)
* fix(ST05): don't descend into subqueries when checking for value table functions [#7692](https://github.com/sqlfluff/sqlfluff/pull/7692) [@nadjichalal](https://github.com/nadjichalal)
* fix: ST10 RHS constant expression redundancy check [#7690](https://github.com/sqlfluff/sqlfluff/pull/7690) [@aayushr7](https://github.com/aayushr7)
* Add dbt 1.11 function() builtin to Jinja apply_dbt_builtins [#7637](https://github.com/sqlfluff/sqlfluff/pull/7637) [@ReinerBRO](https://github.com/ReinerBRO)
* Add table_options to ALTER TABLE in mysql & mariadb [#7411](https://github.com/sqlfluff/sqlfluff/pull/7411) [@WittierDinosaur](https://github.com/WittierDinosaur)


## New Contributors
* [@nadjichalal](https://github.com/nadjichalal) made their first contribution in [#7692](https://github.com/sqlfluff/sqlfluff/pull/7692)
* [@zozo123](https://github.com/zozo123) made their first contribution in [#7694](https://github.com/sqlfluff/sqlfluff/pull/7694)
* [@mauro-lanza](https://github.com/mauro-lanza) made their first contribution in [#7702](https://github.com/sqlfluff/sqlfluff/pull/7702)
* [@jakadam2](https://github.com/jakadam2) made their first contribution in [#7647](https://github.com/sqlfluff/sqlfluff/pull/7647)
* [@cherylschaefer](https://github.com/cherylschaefer) made their first contribution in [#7743](https://github.com/sqlfluff/sqlfluff/pull/7743)
* [@galsakuri](https://github.com/galsakuri) made their first contribution in [#7744](https://github.com/sqlfluff/sqlfluff/pull/7744)
* [@hoodadt](https://github.com/hoodadt) made their first contribution in [#7752](https://github.com/sqlfluff/sqlfluff/pull/7752)
* [@saschabuehrle](https://github.com/saschabuehrle) made their first contribution in [#7651](https://github.com/sqlfluff/sqlfluff/pull/7651)
* [@cloudyun888](https://github.com/cloudyun888) made their first contribution in [#7777](https://github.com/sqlfluff/sqlfluff/pull/7777)
* [@pgrz](https://github.com/pgrz) made their first contribution in [#7786](https://github.com/sqlfluff/sqlfluff/pull/7786)
* [@Scolliq](https://github.com/Scolliq) made their first contribution in [#7791](https://github.com/sqlfluff/sqlfluff/pull/7791)
* [@Jah-yee](https://github.com/Jah-yee) made their first contribution in [#7782](https://github.com/sqlfluff/sqlfluff/pull/7782)
* [@stevebeck89](https://github.com/stevebeck89) made their first contribution in [#7799](https://github.com/sqlfluff/sqlfluff/pull/7799)
* [@Booyaka101](https://github.com/Booyaka101) made their first contribution in [#7810](https://github.com/sqlfluff/sqlfluff/pull/7810)
* [@barry3406](https://github.com/barry3406) made their first contribution in [#7742](https://github.com/sqlfluff/sqlfluff/pull/7742)
* [@ben-duivenvoorden](https://github.com/ben-duivenvoorden) made their first contribution in [#7818](https://github.com/sqlfluff/sqlfluff/pull/7818)
* [@rotempasharel1](https://github.com/rotempasharel1) made their first contribution in [#7797](https://github.com/sqlfluff/sqlfluff/pull/7797)
* [@SAY-5](https://github.com/SAY-5) made their first contribution in [#7834](https://github.com/sqlfluff/sqlfluff/pull/7834)
* [@Cayan](https://github.com/Cayan) made their first contribution in [#7837](https://github.com/sqlfluff/sqlfluff/pull/7837)
* [@jonasboos](https://github.com/jonasboos) made their first contribution in [#7831](https://github.com/sqlfluff/sqlfluff/pull/7831)

## [4.1.0] - 2026-03-26

## Highlights

This minor release expands SQLFluff in four meaningful ways: recursion protection, more
complete Rust-backed execution, broader dialect support, and better performance on large
templated projects.

* Security improvements that protect against resource exhaustion through malicious queries
  by limiting recursion within the parser. Users can configure the new `max_parse_depth`
  config setting to enable deeper parsing in their project if necessary.
* Rust support moves forward again, with Python now able to call Rust apply logic, full lazy
  evaluation in the Rust parser, and more parallel and streaming work in the lint/fix pipeline.
* Oracle and T-SQL both received major grammar expansions, alongside important new support across
  ClickHouse, DuckDB, Databricks, Trino, Hive/SparkSQL, BigQuery, Snowflake, PostgreSQL, and others.
* The dbt templater now includes support for the dbt return builtin, improved thread handling
  from profiles, and fixes for several Jinja edge cases.
* Users also gain more indentation configuration flexibility, plus a wide set of rule and parser
  correctness fixes. Specifically, the ability to skip enforcement of implicit indents for specific
  dialect elements.

Also, welcome to the **nineteen** new contributors! Thanks for your contributions! 🏆

## What’s Changed

* Oracle: add missing grant privileges CONNECT/RESOURCE/TRIGGER [#7677](https://github.com/sqlfluff/sqlfluff/pull/7677) [@saulotoledo](https://github.com/saulotoledo)
* Add double precision type for T-SQL [#7620](https://github.com/sqlfluff/sqlfluff/pull/7620) [@grv87](https://github.com/grv87)
* Fix RF01/RF02 false positives for Redshift UNPIVOT output aliases [#7602](https://github.com/sqlfluff/sqlfluff/pull/7602) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Fix crash on malformed inline config using = syntax [#7672](https://github.com/sqlfluff/sqlfluff/pull/7672) [@shi-vy](https://github.com/shi-vy)
* Recursion check [#7473](https://github.com/sqlfluff/sqlfluff/pull/7473) [@alanmcruickshank](https://github.com/alanmcruickshank)
* chore(rust): bump cargo deps [#7675](https://github.com/sqlfluff/sqlfluff/pull/7675) [@keraion](https://github.com/keraion)
* fix(rust): place remaining `vdebug` behind `verbose-debug` feature [#7674](https://github.com/sqlfluff/sqlfluff/pull/7674) [@keraion](https://github.com/keraion)
* chore: Update deprecated `gitwildmatch` to `gitignore` [#7673](https://github.com/sqlfluff/sqlfluff/pull/7673) [@keraion](https://github.com/keraion)
* Oracle: implement CREATE PACKAGE BODY parsing [#7671](https://github.com/sqlfluff/sqlfluff/pull/7671) [@saulotoledo](https://github.com/saulotoledo)
* Oracle: recognize pseudo-functions USER/UID/SESSION_USER/ORA_ROWSCN [#7663](https://github.com/sqlfluff/sqlfluff/pull/7663) [@saulotoledo](https://github.com/saulotoledo)
* Oracle: support seq.CURRVAL in dotted sequence references [#7665](https://github.com/sqlfluff/sqlfluff/pull/7665) [@saulotoledo](https://github.com/saulotoledo)
* dbt templater: respect threads config from profiles.yml [#7669](https://github.com/sqlfluff/sqlfluff/pull/7669) [@shauneccles](https://github.com/shauneccles)
* PR Acceptance guidelines [#7661](https://github.com/sqlfluff/sqlfluff/pull/7661) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix for empty iterator bug that can occur from Jinja loops [#7643](https://github.com/sqlfluff/sqlfluff/pull/7643) [@shi-vy](https://github.com/shi-vy)
* Oracle: support trigger predicate chains in IF/ELSIF/CASE [#7660](https://github.com/sqlfluff/sqlfluff/pull/7660) [@saulotoledo](https://github.com/saulotoledo)
* ST05: fix dropping expression CTEs from WITH clause [#7536](https://github.com/sqlfluff/sqlfluff/pull/7536) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Fix placeholder colon param incorrectly prefixed with table alias when followed by `::` cast [#7615](https://github.com/sqlfluff/sqlfluff/pull/7615) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* build: remove dangling `noqa` and update docs [#7658](https://github.com/sqlfluff/sqlfluff/pull/7658) [@mxr](https://github.com/mxr)
* Oracle: parse TABLESPACE/STORAGE and other table/index options [#7642](https://github.com/sqlfluff/sqlfluff/pull/7642) [@saulotoledo](https://github.com/saulotoledo)
* Add Hive/SparkSQL support for `FROM ... INSERT ...` multi-insert statements [#7633](https://github.com/sqlfluff/sqlfluff/pull/7633) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Add ClickHouse support for `SELECT * APPLY(...)` [#7654](https://github.com/sqlfluff/sqlfluff/pull/7654) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Handle set expressions in Databricks SQL function RETURN bodies [#7655](https://github.com/sqlfluff/sqlfluff/pull/7655) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* fix: Remove platformdirs version pin, support both < 4.6 and >= 4.6 [#7656](https://github.com/sqlfluff/sqlfluff/pull/7656) [@gboutry](https://github.com/gboutry)
* fix(bigquery): Parse table types in tvf parameters #7650 [#7652](https://github.com/sqlfluff/sqlfluff/pull/7652) [@keraion](https://github.com/keraion)
* Fix RF03 false positive for lambda params in Databricks [#7646](https://github.com/sqlfluff/sqlfluff/pull/7646) [@shauneccles](https://github.com/shauneccles)
* trino: Add OFFSET clause support [#7618](https://github.com/sqlfluff/sqlfluff/pull/7618) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* RF01: ignore Oracle sequence NEXTVAL/CURRVAL pseudocolumn references [#7638](https://github.com/sqlfluff/sqlfluff/pull/7638) [@ReinerBRO](https://github.com/ReinerBRO)
* Parse bracketed `EXCEPT` set expressions in Greenplum [#7632](https://github.com/sqlfluff/sqlfluff/pull/7632) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Fix LT05 duplicating Jinja macro lines when breaking long lines [#7640](https://github.com/sqlfluff/sqlfluff/pull/7640) [@shauneccles](https://github.com/shauneccles)
* Add SQLite RF06 keyword autofix [#7622](https://github.com/sqlfluff/sqlfluff/pull/7622) [@mxr](https://github.com/mxr)
* Oracle: added missing ALTER SESSION statement [#7630](https://github.com/sqlfluff/sqlfluff/pull/7630) [@saulotoledo](https://github.com/saulotoledo)
* Oracle: accept PROFILE DEFAULT in CREATE USER grammar [#7628](https://github.com/sqlfluff/sqlfluff/pull/7628) [@saulotoledo](https://github.com/saulotoledo)
* chore(Rust): update Rust dependencies [#7625](https://github.com/sqlfluff/sqlfluff/pull/7625) [@keraion](https://github.com/keraion)
* Fix `ignore = templating` disabling all lint rules with Python templater [#7617](https://github.com/sqlfluff/sqlfluff/pull/7617) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* feat(rust): Call Rust's apply from Python [#7599](https://github.com/sqlfluff/sqlfluff/pull/7599) [@keraion](https://github.com/keraion)
* feat(runner): Allow streaming render in parallel pipeline [#7616](https://github.com/sqlfluff/sqlfluff/pull/7616) [@keraion](https://github.com/keraion)
* ANSI: handle `IS [NOT] DISTINCT FROM` comparison statement [#7556](https://github.com/sqlfluff/sqlfluff/pull/7556) [@peterbud](https://github.com/peterbud)
* Oracle: add JSON_TABLE support with FOR ORDINALITY column parsing [#7560](https://github.com/sqlfluff/sqlfluff/pull/7560) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Add `return` dbt builtin [#7584](https://github.com/sqlfluff/sqlfluff/pull/7584) [@mrichards42](https://github.com/mrichards42)
* DuckDB: Support trailing commas in PIVOT and UNPIVOT expressions [#7612](https://github.com/sqlfluff/sqlfluff/pull/7612) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Add PERCENTILE_CONT / WITHIN GROUP support for Databricks dialect [#7614](https://github.com/sqlfluff/sqlfluff/pull/7614) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Parallelize file rendering prior to linting/fixing [#7129](https://github.com/sqlfluff/sqlfluff/pull/7129) [@axyjo](https://github.com/axyjo)
* Databricks: parse MERGE clauses with NOT MATCHED BY TARGET/SOURCE (fixes #7608) [#7610](https://github.com/sqlfluff/sqlfluff/pull/7610) [@api2062](https://github.com/api2062)
* feat(sqlfluffrs): auto-generate dialect sources during maturin/cargo [#7579](https://github.com/sqlfluff/sqlfluff/pull/7579) [@keraion](https://github.com/keraion)
* Fix dbt templater failing to resolve local packages via symlinks [#7537](https://github.com/sqlfluff/sqlfluff/pull/7537) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Redshift: fix GRANT with multiple GROUP targets fails to parse [#7563](https://github.com/sqlfluff/sqlfluff/pull/7563) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* T-SQL: Support WITH termination clause for ALTER DATABASE SET [#7586](https://github.com/sqlfluff/sqlfluff/pull/7586) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* fix(tsql): allow PERIOD FOR SYSTEM_TIME in ALTER TABLE ADD [#7609](https://github.com/sqlfluff/sqlfluff/pull/7609) [@api2062](https://github.com/api2062)
* Handle invalid pyproject.toml parse errors [#7593](https://github.com/sqlfluff/sqlfluff/pull/7593) [@alanmcruickshank](https://github.com/alanmcruickshank)
* fix(duckdb): Allow trailing commas in map literals [#7606](https://github.com/sqlfluff/sqlfluff/pull/7606) [@keraion](https://github.com/keraion)
* fix: Respect inline `noqa` directives in `sqlfluff parse` for PRS/TMP violations [#7604](https://github.com/sqlfluff/sqlfluff/pull/7604) [@peterbud](https://github.com/peterbud)
* MySQL/MariaDB: Fix parsing of `VALUES()` function nested in expressions for `ON DUPLICATE KEY UPDATE` [#7603](https://github.com/sqlfluff/sqlfluff/pull/7603) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* StarRocks: add support for INSERT OVERWRITE [#7601](https://github.com/sqlfluff/sqlfluff/pull/7601) [@andystenhe](https://github.com/andystenhe)
* Fix: Jinja empty-rendering variable adjacent to quotes corrupts SQL during fix [#7582](https://github.com/sqlfluff/sqlfluff/pull/7582) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* build: migrate linting and formatting checks to Ruff [#7597](https://github.com/sqlfluff/sqlfluff/pull/7597) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Duckdb: Add parsing support for MAP literal syntax [#7564](https://github.com/sqlfluff/sqlfluff/pull/7564) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Fix TSQL `CREATE TYPE ... FROM` to support data types with precision/scale [#7596](https://github.com/sqlfluff/sqlfluff/pull/7596) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* ClickHouse: Fix parsing of SETTINGS clause in UNION queries [#7600](https://github.com/sqlfluff/sqlfluff/pull/7600) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* T-SQL: add support for `CREATE EXTERNAL TABLE AS SELECT` (CETAS) [#7595](https://github.com/sqlfluff/sqlfluff/pull/7595) [@samgusick](https://github.com/samgusick)
* docs: do not use pandoc for rule generation [#7573](https://github.com/sqlfluff/sqlfluff/pull/7573) [@peterbud](https://github.com/peterbud)
* chore(docs): Update dev dependencies [#7591](https://github.com/sqlfluff/sqlfluff/pull/7591) [@keraion](https://github.com/keraion)
* build: set base_python for dbt and python tests [#7592](https://github.com/sqlfluff/sqlfluff/pull/7592) [@peterbud](https://github.com/peterbud)
* T-SQL: add `CREATE FULLTEXT STOPLIST` statement support [#7574](https://github.com/sqlfluff/sqlfluff/pull/7574) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* MySQL: fix CAST(... AS SIGNED/UNSIGNED INTEGER) parsing failure [#7559](https://github.com/sqlfluff/sqlfluff/pull/7559) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* T-SQL: Support PUBLIC principal in GRANT/DENY/REVOKE statements [#7581](https://github.com/sqlfluff/sqlfluff/pull/7581) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* BigQuery: support chained function calls like (x).UPPER() [#7577](https://github.com/sqlfluff/sqlfluff/pull/7577) [@ko-ya346](https://github.com/ko-ya346)
* Trino: fix parsing of `json_array` with `NULL ON NULL` and `RETURNING` clauses [#7561](https://github.com/sqlfluff/sqlfluff/pull/7561) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* TSQL: parsing support for XML SCHEMA COLLECTION statements, typed XML and datatype methods [#7578](https://github.com/sqlfluff/sqlfluff/pull/7578) [@dpurfield](https://github.com/dpurfield)
* Rust: configurable runaway parse limits [#7571](https://github.com/sqlfluff/sqlfluff/pull/7571) [@keraion](https://github.com/keraion)
* Rust Parser: full lazy evaluation, fix Rust's MatchResult.apply [#7566](https://github.com/sqlfluff/sqlfluff/pull/7566) [@keraion](https://github.com/keraion)
* Fix CV11 IndexError on shorthand cast with null/boolean literals [#7568](https://github.com/sqlfluff/sqlfluff/pull/7568) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* fix: make encoding autodetect deterministic [#7575](https://github.com/sqlfluff/sqlfluff/pull/7575) [@peterbud](https://github.com/peterbud)
* Add SET COMPRESSION syntax in Postgres for ALTER TABLE statement. [#7565](https://github.com/sqlfluff/sqlfluff/pull/7565) [@mvastarelli](https://github.com/mvastarelli)
* fix: Add deterministic cleanup in linter.py [#7557](https://github.com/sqlfluff/sqlfluff/pull/7557) [@peterbud](https://github.com/peterbud)
* feat(Clickhouse): Add QUALIFY keyword and grammar to Clickhouse [#7558](https://github.com/sqlfluff/sqlfluff/pull/7558) [@duvenagep](https://github.com/duvenagep)
* Add QUALIFY clause support to StarRocks dialect [#7514](https://github.com/sqlfluff/sqlfluff/pull/7514) [@vdozal](https://github.com/vdozal)
* Snowflake: Expand CREATE/ALTER DATABASE support [#7517](https://github.com/sqlfluff/sqlfluff/pull/7517) [@xevgeny](https://github.com/xevgeny)
* docs: Explain `line_position` and `keyword_line_position` [#7555](https://github.com/sqlfluff/sqlfluff/pull/7555) [@peterbud](https://github.com/peterbud)
* CV06: properly detect statement terminator [#7552](https://github.com/sqlfluff/sqlfluff/pull/7552) [@peterbud](https://github.com/peterbud)
* Fix CV06 false positive for BigQuery procedures with `require_final_semicolon` [#7534](https://github.com/sqlfluff/sqlfluff/pull/7534) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* BigQuery: Fix ARRAY_AGG, ARRAY_CONCAT_AGG, and STRING_AGG unparsable when used as window functions [#7539](https://github.com/sqlfluff/sqlfluff/pull/7539) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Fix LT15 falsely removing CTE-separating blank lines required by LT08 [#7542](https://github.com/sqlfluff/sqlfluff/pull/7542) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Add `.pkb` to default `sql_file_exts` [#7541](https://github.com/sqlfluff/sqlfluff/pull/7541) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Add option to skip enforcing implicit indents for specific element types [#7540](https://github.com/sqlfluff/sqlfluff/pull/7540) [@sebastien-irco](https://github.com/sebastien-irco)
* Fix skip_indentation_in not stripping whitespace from comma-separated values [#7538](https://github.com/sqlfluff/sqlfluff/pull/7538) [@sebastien-irco](https://github.com/sebastien-irco)
* Oracle: Redesign slash as buffer executor [#7498](https://github.com/sqlfluff/sqlfluff/pull/7498) [@saulotoledo](https://github.com/saulotoledo)
* Update broken Oracle PL/SQL link [#7482](https://github.com/sqlfluff/sqlfluff/pull/7482) [@AbhishekASLK](https://github.com/AbhishekASLK)
* Fix ST09 incorrectly reordering directional operators (e.g. PostgreSQL `~`) [#7520](https://github.com/sqlfluff/sqlfluff/pull/7520) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* postgres: Add support for psql meta-commands \copy and \set [#7528](https://github.com/sqlfluff/sqlfluff/pull/7528) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Add support for DuckDB numeric operators (**, !, @) [#7507](https://github.com/sqlfluff/sqlfluff/pull/7507) [@peterbud](https://github.com/peterbud)
* tsql: Add RESTORE DATABASE statement grammar [#7525](https://github.com/sqlfluff/sqlfluff/pull/7525) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Update slack invite and add bluesky link [#7532](https://github.com/sqlfluff/sqlfluff/pull/7532) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix mistaken word in README.md [#7530](https://github.com/sqlfluff/sqlfluff/pull/7530) [@dekins-yousician](https://github.com/dekins-yousician)
* build: Add Rust toolchain in "Create release pull request" workflow [#7523](https://github.com/sqlfluff/sqlfluff/pull/7523) [@peterbud](https://github.com/peterbud)
* chore: update license date [#7480](https://github.com/sqlfluff/sqlfluff/pull/7480) [@AbhishekASLK](https://github.com/AbhishekASLK)
* fix(clickhouse): add view and dictionary grammar options [#7513](https://github.com/sqlfluff/sqlfluff/pull/7513) [@rkinwork](https://github.com/rkinwork)
* Databricks: Fixes for Create MV Statement [#7522](https://github.com/sqlfluff/sqlfluff/pull/7522) [@nathanthorell](https://github.com/nathanthorell)
* Add extra test coverage for jinja multi-path linting [#7518](https://github.com/sqlfluff/sqlfluff/pull/7518) [@alanmcruickshank](https://github.com/alanmcruickshank)
* TSQL: Add support for DBCC statements [#7515](https://github.com/sqlfluff/sqlfluff/pull/7515) [@nathanthorell](https://github.com/nathanthorell)
* TSQL native func, identity func, exec str with options [#7516](https://github.com/sqlfluff/sqlfluff/pull/7516) [@dpurfield](https://github.com/dpurfield)
* Add support for DuckDB column index syntax (#<number>) [#7508](https://github.com/sqlfluff/sqlfluff/pull/7508) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Add T-SQL PREDICT statement support for machine learning predictions [#7509](https://github.com/sqlfluff/sqlfluff/pull/7509) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* fix(clickhouse): tighten parametric type spacing tests and add Time64… [#7501](https://github.com/sqlfluff/sqlfluff/pull/7501) [@rkinwork](https://github.com/rkinwork)
* Add CHANGE_TRACKING clause to Snowflake dialect [#7506](https://github.com/sqlfluff/sqlfluff/pull/7506) [@davidfierro](https://github.com/davidfierro)
* Support for Snowflake DCM Projects `DEFINE` keyword [#7505](https://github.com/sqlfluff/sqlfluff/pull/7505) [@robert-norberg](https://github.com/robert-norberg)
* TSQL parsing issues: table var w index, create login, neg identity seed, alter drop [column/constraint] [#7499](https://github.com/sqlfluff/sqlfluff/pull/7499) [@dpurfield](https://github.com/dpurfield)
* Add support for additional `OPENROWSET(BULK)` options [#7491](https://github.com/sqlfluff/sqlfluff/pull/7491) [@lynndb0](https://github.com/lynndb0)
* Oracle: Add support for referencing correlation names as pseudorecords [#7496](https://github.com/sqlfluff/sqlfluff/pull/7496) [@saulotoledo](https://github.com/saulotoledo)
* Docs: document pyproject.toml ignore_paths for ignored files [#7500](https://github.com/sqlfluff/sqlfluff/pull/7500) [@minwoobyeon](https://github.com/minwoobyeon)
* TSQL: use `ColonDelimiterSegment` in JSON key-value pairs grammar [#7494](https://github.com/sqlfluff/sqlfluff/pull/7494) [@peterbud](https://github.com/peterbud)
* [T-SQL] Parser supporting money literals and inline indexes [#7471](https://github.com/sqlfluff/sqlfluff/pull/7471) [@dpurfield](https://github.com/dpurfield)
* SparkSQL: Enforce mandatory length for VARCHAR/CHAR/CHARACTER [#7459](https://github.com/sqlfluff/sqlfluff/pull/7459) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Add ClickHouse-specific GRANT privilege support [#7479](https://github.com/sqlfluff/sqlfluff/pull/7479) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Fix/clickhouse tuple access 3816 [#7483](https://github.com/sqlfluff/sqlfluff/pull/7483) [@rkinwork](https://github.com/rkinwork)
* Fix AM07 crash on DuckDB FROM-first syntax (omitted SELECT) [#7463](https://github.com/sqlfluff/sqlfluff/pull/7463) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Add ClickHouse ALTER TABLE UPDATE/DELETE mutation support [#7445](https://github.com/sqlfluff/sqlfluff/pull/7445) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* fix: pin `platformdirs` to <4.6.0 [#7488](https://github.com/sqlfluff/sqlfluff/pull/7488) [@peterbud](https://github.com/peterbud)
* rust: strip debug info [#7477](https://github.com/sqlfluff/sqlfluff/pull/7477) [@keraion](https://github.com/keraion)
* Adds support for `%ROWTYPE` parameters in Oracle. [#7476](https://github.com/sqlfluff/sqlfluff/pull/7476) [@joaostorrer](https://github.com/joaostorrer)
* feat(vertica): add support for lambda expressions [#7346](https://github.com/sqlfluff/sqlfluff/pull/7346) [@rkinwork](https://github.com/rkinwork)
* Fix SparkSQL DIV operator inheritance to support linting rules [#7470](https://github.com/sqlfluff/sqlfluff/pull/7470) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* fix(LT08): Skip blank line requirement for PostgreSQL CYCLE/SEARCH clauses [#7468](https://github.com/sqlfluff/sqlfluff/pull/7468) [@oulmoukenza](https://github.com/oulmoukenza)

## New Contributors

* [@rkinwork](https://github.com/rkinwork) made their first contribution in [#7346](https://github.com/sqlfluff/sqlfluff/pull/7346)
* [@minwoobyeon](https://github.com/minwoobyeon) made their first contribution in [#7500](https://github.com/sqlfluff/sqlfluff/pull/7500)
* [@davidfierro](https://github.com/davidfierro) made their first contribution in [#7506](https://github.com/sqlfluff/sqlfluff/pull/7506)
* [@AbhishekASLK](https://github.com/AbhishekASLK) made their first contribution in [#7480](https://github.com/sqlfluff/sqlfluff/pull/7480)
* [@dekins-yousician](https://github.com/dekins-yousician) made their first contribution in [#7530](https://github.com/sqlfluff/sqlfluff/pull/7530)
* [@sebastien-irco](https://github.com/sebastien-irco) made their first contribution in [#7538](https://github.com/sqlfluff/sqlfluff/pull/7538)
* [@xevgeny](https://github.com/xevgeny) made their first contribution in [#7517](https://github.com/sqlfluff/sqlfluff/pull/7517)
* [@vdozal](https://github.com/vdozal) made their first contribution in [#7514](https://github.com/sqlfluff/sqlfluff/pull/7514)
* [@duvenagep](https://github.com/duvenagep) made their first contribution in [#7558](https://github.com/sqlfluff/sqlfluff/pull/7558)
* [@ko-ya346](https://github.com/ko-ya346) made their first contribution in [#7577](https://github.com/sqlfluff/sqlfluff/pull/7577)
* [@andystenhe](https://github.com/andystenhe) made their first contribution in [#7601](https://github.com/sqlfluff/sqlfluff/pull/7601)
* [@api2062](https://github.com/api2062) made their first contribution in [#7609](https://github.com/sqlfluff/sqlfluff/pull/7609)
* [@axyjo](https://github.com/axyjo) made their first contribution in [#7129](https://github.com/sqlfluff/sqlfluff/pull/7129)
* [@mrichards42](https://github.com/mrichards42) made their first contribution in [#7584](https://github.com/sqlfluff/sqlfluff/pull/7584)
* [@shauneccles](https://github.com/shauneccles) made their first contribution in [#7640](https://github.com/sqlfluff/sqlfluff/pull/7640)
* [@ReinerBRO](https://github.com/ReinerBRO) made their first contribution in [#7638](https://github.com/sqlfluff/sqlfluff/pull/7638)
* [@gboutry](https://github.com/gboutry) made their first contribution in [#7656](https://github.com/sqlfluff/sqlfluff/pull/7656)
* [@shi-vy](https://github.com/shi-vy) made their first contribution in [#7643](https://github.com/sqlfluff/sqlfluff/pull/7643)
* [@grv87](https://github.com/grv87) made their first contribution in [#7620](https://github.com/sqlfluff/sqlfluff/pull/7620)

## [4.0.4] - 2026-02-08

## Highlights

This is a re-release of 4.0.1 which had issues in initial deployment.

## What’s Changed

* Fix rust package publish workflow [#7464](https://github.com/sqlfluff/sqlfluff/pull/7464) [@alanmcruickshank](https://github.com/alanmcruickshank)

## [4.0.4a1] - 2026-02-08

## Highlights

Testing release to confirm functionality of rust publish script.

## What’s Changed

* Fix rust package publish workflow [#7464](https://github.com/sqlfluff/sqlfluff/pull/7464) [@alanmcruickshank](https://github.com/alanmcruickshank)

## [4.0.3] - 2026-02-08

Release 4.0.2 & 4.0.3 due to deploy issues with 4.0.1

## [4.0.1] - 2026-02-08

## Highlights

This is a bugfix and dialect enhancement release following the 4.0.0 major release.

* Python 3.14 is now officially supported.
* Rule fixes for ST02, ST06, CP02, RF03, and indentation handling.
* New SARIF output format for better CI/CD integration.
* Dialect improvements across T-SQL, Snowflake, PostgreSQL, BigQuery, DuckDB,
  ClickHouse, Oracle, Databricks, and SQLite.

This release also includes the first contributions from **fourteen** new contributors!
Welcome to the project and thank you for your contributions.

## What’s Changed

* Add correct indentation for exception blocks in Oracle PL/SQL [#7424](https://github.com/sqlfluff/sqlfluff/pull/7424) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* Improve the AST for Grant/ Revoke statements [#7457](https://github.com/sqlfluff/sqlfluff/pull/7457) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Support Python 3.14 [#7454](https://github.com/sqlfluff/sqlfluff/pull/7454) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Fix ST02/L043 corruption of Simple CASE statements [#7432](https://github.com/sqlfluff/sqlfluff/pull/7432) [@Tanishq3031881](https://github.com/Tanishq3031881)
* chore: Add Triage Agent for issue reproduction process (experimental) [#7433](https://github.com/sqlfluff/sqlfluff/pull/7433) [@peterbud](https://github.com/peterbud)
* docs: dbt templater: remove sections about old unsupported dbt versions [#7382](https://github.com/sqlfluff/sqlfluff/pull/7382) [@MatthijsKok](https://github.com/MatthijsKok)
* Duckdb: Trailing commas in values clause [#7453](https://github.com/sqlfluff/sqlfluff/pull/7453) [@WittierDinosaur](https://github.com/WittierDinosaur)
* build: Optimize pre-commit workflow [#7452](https://github.com/sqlfluff/sqlfluff/pull/7452) [@peterbud](https://github.com/peterbud)
* Add ALTER SYSTEM statement support for PostgreSQL dialect [#7448](https://github.com/sqlfluff/sqlfluff/pull/7448) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* T-SQL Parser issues with OPENJSON, ordered set select, and cursor keyword order [#7449](https://github.com/sqlfluff/sqlfluff/pull/7449) [@dpurfield](https://github.com/dpurfield)
* Support globs in COMMA_SEPARATED_PATH_KEYS [#7414](https://github.com/sqlfluff/sqlfluff/pull/7414) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Add error messages for templating/parsing errors on `sqlfluff fix` [#7381](https://github.com/sqlfluff/sqlfluff/pull/7381) [@annebelleo](https://github.com/annebelleo)
* Snowflake: Enhance create dynamic table statement parsing [#7436](https://github.com/sqlfluff/sqlfluff/pull/7436) [@gmkr0](https://github.com/gmkr0)
* build: Further workflow optimizations [#7438](https://github.com/sqlfluff/sqlfluff/pull/7438) [@peterbud](https://github.com/peterbud)
* Bump time from 0.3.44 to 0.3.47 in /sqlfluffrs [#7439](https://github.com/sqlfluff/sqlfluff/pull/7439) [@[dependabot[bot]](https://github.com/apps/dependabot)](https://github.com/[dependabot[bot]](https://github.com/apps/dependabot))
* Add Snowflake Workspaces support [#7437](https://github.com/sqlfluff/sqlfluff/pull/7437) [@kokorin](https://github.com/kokorin)
* T-SQL: fix parse of convert, updatable cursor syntax and TOP in UPDATE/INSERT statements [#7431](https://github.com/sqlfluff/sqlfluff/pull/7431) [@dpurfield](https://github.com/dpurfield)
* Allow align columns when using leading comma [#6720](https://github.com/sqlfluff/sqlfluff/pull/6720) [@vinceyyy](https://github.com/vinceyyy)
* ClickHouse: Add settings clause to ALTER TABLE statement [#7429](https://github.com/sqlfluff/sqlfluff/pull/7429) [@ttanay](https://github.com/ttanay)
* Bump bytes from 1.11.0 to 1.11.1 in /sqlfluffrs [#7430](https://github.com/sqlfluff/sqlfluff/pull/7430) [@[dependabot[bot]](https://github.com/apps/dependabot)](https://github.com/[dependabot[bot]](https://github.com/apps/dependabot))
* Support SARIF output format [#7413](https://github.com/sqlfluff/sqlfluff/pull/7413) [@WittierDinosaur](https://github.com/WittierDinosaur)
* build: Updating CI/CD Infrastructure [#7420](https://github.com/sqlfluff/sqlfluff/pull/7420) [@peterbud](https://github.com/peterbud)
* docs: Update base path in VitePress configuration [#7423](https://github.com/sqlfluff/sqlfluff/pull/7423) [@peterbud](https://github.com/peterbud)
* Adds custom Python recursion limit value as an option [#7401](https://github.com/sqlfluff/sqlfluff/pull/7401) [@samgusick](https://github.com/samgusick)
* docs: Add a new VitePress based documentation site [#7358](https://github.com/sqlfluff/sqlfluff/pull/7358) [@peterbud](https://github.com/peterbud)
* Snowflake: Support dynamic table grants [#7408](https://github.com/sqlfluff/sqlfluff/pull/7408) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Duckdb: Allow CTEs in Insert statements [#7418](https://github.com/sqlfluff/sqlfluff/pull/7418) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Make CP02 ignore templated slices [#7419](https://github.com/sqlfluff/sqlfluff/pull/7419) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Bigquery: Correct order of operations for select statement [#7421](https://github.com/sqlfluff/sqlfluff/pull/7421) [@WittierDinosaur](https://github.com/WittierDinosaur)
* [tsql] parse issues related to security ALTER USER/ROLE/AUTHORIZATION & some GRANTS [#7406](https://github.com/sqlfluff/sqlfluff/pull/7406) [@dpurfield](https://github.com/dpurfield)
* Fix double print of highlights in changelog [#7417](https://github.com/sqlfluff/sqlfluff/pull/7417) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Disable CV01 for teradata [#7409](https://github.com/sqlfluff/sqlfluff/pull/7409) [@WittierDinosaur](https://github.com/WittierDinosaur)
* TSQL: fix JSON function grammar semantic [#7416](https://github.com/sqlfluff/sqlfluff/pull/7416) [@peterbud](https://github.com/peterbud)
* Support underscores in numeric literals in Postgres and DuckDB [#7407](https://github.com/sqlfluff/sqlfluff/pull/7407) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Bigquery: Support Hexadecimal Integer Literals [#7412](https://github.com/sqlfluff/sqlfluff/pull/7412) [@WittierDinosaur](https://github.com/WittierDinosaur)
* TSQL: Add support for all missing T-SQL JSON functions [#7410](https://github.com/sqlfluff/sqlfluff/pull/7410) [@peterbud](https://github.com/peterbud)
* Databricks: Separate CREATE VIEW from CREATE MATERIALIZED VIEW parsing [#7405](https://github.com/sqlfluff/sqlfluff/pull/7405) [@nathanthorell](https://github.com/nathanthorell)
* feat(snowflake): Add support for DIRECTED joins [#7402](https://github.com/sqlfluff/sqlfluff/pull/7402) [@Daniel-Wiszowaty](https://github.com/Daniel-Wiszowaty)
* Add ANSI quantified comparison operators (ANY/ALL/SOME) [#7398](https://github.com/sqlfluff/sqlfluff/pull/7398) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* DuckDB: Add support for SET [#7404](https://github.com/sqlfluff/sqlfluff/pull/7404) [@aammett](https://github.com/aammett)
* fix(ST06): prevent corruption of CREATE VIEW with explicit columns list [#7263](https://github.com/sqlfluff/sqlfluff/pull/7263) [@oulmoukenza](https://github.com/oulmoukenza)
* DuckDB: parse simplified UNPIVOT `ON` expressions and `INTO` optional [#7394](https://github.com/sqlfluff/sqlfluff/pull/7394) [@hamza-dri](https://github.com/hamza-dri)
* tsql alter table rebuild and drop without constraint keyword [#7393](https://github.com/sqlfluff/sqlfluff/pull/7393) [@dpurfield](https://github.com/dpurfield)
* Adds support for `INSERT ALL` and error logging in `INSERT` in Oracle. [#7347](https://github.com/sqlfluff/sqlfluff/pull/7347) [@joaostorrer](https://github.com/joaostorrer)
* Fix: handles dotted notation in INI config files for Jinja context [#7373](https://github.com/sqlfluff/sqlfluff/pull/7373) [@shuting-zhang-gh](https://github.com/shuting-zhang-gh)
* SQLite: Add support for blob and hexadecimal literals [#7332](https://github.com/sqlfluff/sqlfluff/pull/7332) [@franloza](https://github.com/franloza)
* Rust parser: Add `AnyNumberOf` context helper functions [#7390](https://github.com/sqlfluff/sqlfluff/pull/7390) [@keraion](https://github.com/keraion)
* Add plural interval datetime units support for DuckDB [#7387](https://github.com/sqlfluff/sqlfluff/pull/7387) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* DuckDB: Add support for parenthesized expressions in INTERVAL [#7388](https://github.com/sqlfluff/sqlfluff/pull/7388) [@franloza](https://github.com/franloza)
* TSQL: Add support for OPENROWSET(BULK) multiple file paths [#7329](https://github.com/sqlfluff/sqlfluff/pull/7329) [@lynndb0](https://github.com/lynndb0)
* Improves the parsing of `GRANT` and `REVOKE` statements in Oracle. [#7338](https://github.com/sqlfluff/sqlfluff/pull/7338) [@joaostorrer](https://github.com/joaostorrer)
* Rust: Migrate pyo3 items out of sqlfluffrs_types [#7386](https://github.com/sqlfluff/sqlfluff/pull/7386) [@keraion](https://github.com/keraion)
* T-SQL: Support INDEX = hint syntax without brackets [#7344](https://github.com/sqlfluff/sqlfluff/pull/7344) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* docs: replace aliases in rule table with core rule specification [#7337](https://github.com/sqlfluff/sqlfluff/pull/7337) [@annebelleo](https://github.com/annebelleo)
* fix(alignment): use `indent_unit` tab when configured [#7289](https://github.com/sqlfluff/sqlfluff/pull/7289) [@peterbud](https://github.com/peterbud)
* feat(parse): export position info in JSON/YAML output [#7294](https://github.com/sqlfluff/sqlfluff/pull/7294) [@peterbud](https://github.com/peterbud)
* Reserve "DEFAULT" in snowflake dialect [#7274](https://github.com/sqlfluff/sqlfluff/pull/7274) [@alanmcruickshank](https://github.com/alanmcruickshank)
* fix(RF03): don't treat COLLATE clauses as unqualified references [#7334](https://github.com/sqlfluff/sqlfluff/pull/7334) [@peterbud](https://github.com/peterbud)
* TSQL: add support for NEXT VALUE FOR with OVER clause [#7335](https://github.com/sqlfluff/sqlfluff/pull/7335) [@peterbud](https://github.com/peterbud)
* BigQuery: Add support for limit clause in aggregate functions [#7370](https://github.com/sqlfluff/sqlfluff/pull/7370) [@annebelleo](https://github.com/annebelleo)
* CI: Update black to v26 [#7376](https://github.com/sqlfluff/sqlfluff/pull/7376) [@keraion](https://github.com/keraion)
* Rust: remove generated files from source control [#7371](https://github.com/sqlfluff/sqlfluff/pull/7371) [@keraion](https://github.com/keraion)

## New Contributors

* [@shuting-zhang-gh](https://github.com/shuting-zhang-gh) made their first contribution in [#7373](https://github.com/sqlfluff/sqlfluff/pull/7373)
* [@dpurfield](https://github.com/dpurfield) made their first contribution in [#7393](https://github.com/sqlfluff/sqlfluff/pull/7393)
* [@hamza-dri](https://github.com/hamza-dri) made their first contribution in [#7394](https://github.com/sqlfluff/sqlfluff/pull/7394)
* [@oulmoukenza](https://github.com/oulmoukenza) made their first contribution in [#7263](https://github.com/sqlfluff/sqlfluff/pull/7263)
* [@aammett](https://github.com/aammett) made their first contribution in [#7404](https://github.com/sqlfluff/sqlfluff/pull/7404)
* [@Daniel-Wiszowaty](https://github.com/Daniel-Wiszowaty) made their first contribution in [#7402](https://github.com/sqlfluff/sqlfluff/pull/7402)
* [@samgusick](https://github.com/samgusick) made their first contribution in [#7401](https://github.com/sqlfluff/sqlfluff/pull/7401)
* [@[dependabot[bot]](https://github.com/apps/dependabot)](https://github.com/[dependabot[bot]](https://github.com/apps/dependabot)) made their first contribution in [#7430](https://github.com/sqlfluff/sqlfluff/pull/7430)
* [@ttanay](https://github.com/ttanay) made their first contribution in [#7429](https://github.com/sqlfluff/sqlfluff/pull/7429)
* [@vinceyyy](https://github.com/vinceyyy) made their first contribution in [#6720](https://github.com/sqlfluff/sqlfluff/pull/6720)
* [@kokorin](https://github.com/kokorin) made their first contribution in [#7437](https://github.com/sqlfluff/sqlfluff/pull/7437)
* [@gmkr0](https://github.com/gmkr0) made their first contribution in [#7436](https://github.com/sqlfluff/sqlfluff/pull/7436)
* [@MatthijsKok](https://github.com/MatthijsKok) made their first contribution in [#7382](https://github.com/sqlfluff/sqlfluff/pull/7382)
* [@Tanishq3031881](https://github.com/Tanishq3031881) made their first contribution in [#7432](https://github.com/sqlfluff/sqlfluff/pull/7432)

## [4.0.0] - 2026-01-15

## Highlights

This major release brings support for internal rust optimisations. Rust support is still
effectively in _beta_ and is available on an **opt in** basis. To take advantage of these
performance improvements, users can install `sqlfluff[rs]` to get the parser and lexer running
in rust. The current implementation does yield noticeable gains on large files and projects -
although for small individual files, the overhead of moving data into rust means that
performance is a tiny bit slower. Functionality has proven fairly stable during pre-release
testing, and we anticipate that the rust implementations will become defaults from 5.0 onwards.

**We advise testing the rust package in a development environment before going direct to production**.

A massive shout out to [@keraion](https://github.com/keraion), who's been leading the way on this effort.

Additionally in this release:

* We drop support for dbt 1.4 and older, and include support for dbt 1.10.
* We add the capability to force implicit indents.
* Bufixes for CV12 and RF01.
* Tons of docs and dialect improvements.

## What’s Changed

* Databricks: Add support for AUTO CDC INTO and CREATE FLOW [#7360](https://github.com/sqlfluff/sqlfluff/pull/7360) [@TheCleric](https://github.com/TheCleric)
* Optimise rust implementation by using sparse representations [#7354](https://github.com/sqlfluff/sqlfluff/pull/7354) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Update .gitattributes to exclude generated Rust code [#7356](https://github.com/sqlfluff/sqlfluff/pull/7356) [@keraion](https://github.com/keraion)
* docs: Update gettingstarted.rst [#7353](https://github.com/sqlfluff/sqlfluff/pull/7353) [@annebelleo](https://github.com/annebelleo)
* Sort reserved keywords in anti_template regex for deterministic output [#7339](https://github.com/sqlfluff/sqlfluff/pull/7339) [@keraion](https://github.com/keraion)
* Initial implementation of the Rust parser [#7342](https://github.com/sqlfluff/sqlfluff/pull/7342) [@keraion](https://github.com/keraion)
* Add INCLUDE and WHERE clause support to T-SQL inline table indexes [#7352](https://github.com/sqlfluff/sqlfluff/pull/7352) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* docs: Update tox installation command [#7336](https://github.com/sqlfluff/sqlfluff/pull/7336) [@annebelleo](https://github.com/annebelleo)
* Adds support for associative array of collections in Oracle. [#7330](https://github.com/sqlfluff/sqlfluff/pull/7330) [@joaostorrer](https://github.com/joaostorrer)
* databricks: support for named parameters [#7204](https://github.com/sqlfluff/sqlfluff/pull/7204) [@kyletl](https://github.com/kyletl)
* Adds support for `CREATE SYNONYM`, `DROP SYNONYM` and `ALTER SYNONYM` statements in Oracle. [#7291](https://github.com/sqlfluff/sqlfluff/pull/7291) [@joaostorrer](https://github.com/joaostorrer)
* TSQL: Enhance GROUP BY clause to support T-SQL specific terminators [#7327](https://github.com/sqlfluff/sqlfluff/pull/7327) [@peterbud](https://github.com/peterbud)
* DuckDB - add support for IN operator on strings, lists, and columns [#7273](https://github.com/sqlfluff/sqlfluff/pull/7273) [@stevenlw-porpoise](https://github.com/stevenlw-porpoise)
* Postgres: Add support for composite-value expansion [#7322](https://github.com/sqlfluff/sqlfluff/pull/7322) [@annebelleo](https://github.com/annebelleo)
* TSQL: Change DATASOURCE to DATA_SOURCE in openrowset(bulk...) [#7316](https://github.com/sqlfluff/sqlfluff/pull/7316) [@lynndb0](https://github.com/lynndb0)
* Postgres: Identify type names for `CREATE TYPE` and `ALTER TYPE` [#7314](https://github.com/sqlfluff/sqlfluff/pull/7314) [@annebelleo](https://github.com/annebelleo)
* Postgres: add support for RETURNING clause [#7317](https://github.com/sqlfluff/sqlfluff/pull/7317) [@annebelleo](https://github.com/annebelleo)
* TSQL: add fulltext catalog and openxml plus other fixes [#7311](https://github.com/sqlfluff/sqlfluff/pull/7311) [@nathanthorell](https://github.com/nathanthorell)
* BigQuery: add support for FORMAT clause [#7310](https://github.com/sqlfluff/sqlfluff/pull/7310) [@annebelleo](https://github.com/annebelleo)
* BigQuery: explicitly define data types [#7305](https://github.com/sqlfluff/sqlfluff/pull/7305) [@annebelleo](https://github.com/annebelleo)
* CI: Update macos runners [#7270](https://github.com/sqlfluff/sqlfluff/pull/7270) [@keraion](https://github.com/keraion)
* chore(snowflake): alter dynamic table (un)set delimited values [#7279](https://github.com/sqlfluff/sqlfluff/pull/7279) [@mrlannigan](https://github.com/mrlannigan)
* fix(rebreak): unhandled `NotImplementedError` exception [#7285](https://github.com/sqlfluff/sqlfluff/pull/7285) [@peterbud](https://github.com/peterbud)
* Adds support for `CREATE DATABASE LINK`, `DROP DATABASE LINK` and `ALTER DATABASE LINK` statements in Oracle. [#7284](https://github.com/sqlfluff/sqlfluff/pull/7284) [@joaostorrer](https://github.com/joaostorrer)
* update duckdb FILTER clause to make WHERE keyword optional [#7271](https://github.com/sqlfluff/sqlfluff/pull/7271) [@stevenlw-porpoise](https://github.com/stevenlw-porpoise)
* TSQL: allow special characters in variable and table names [#7262](https://github.com/sqlfluff/sqlfluff/pull/7262) [@peterbud](https://github.com/peterbud)
* Adds support for `ENABLE/DISABLE` clause after constraints in `CREATE TABLE` statements in Oracle. [#7250](https://github.com/sqlfluff/sqlfluff/pull/7250) [@joaostorrer](https://github.com/joaostorrer)
* Fix click version constraint, bumping to 8.3.x [#7297](https://github.com/sqlfluff/sqlfluff/pull/7297) [@serl](https://github.com/serl)
* TSQL: new rule to remove empty batches [#7280](https://github.com/sqlfluff/sqlfluff/pull/7280) [@peterbud](https://github.com/peterbud)
* Docs notes on releasing 4.0 [#7264](https://github.com/sqlfluff/sqlfluff/pull/7264) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add instructions for agents [#7261](https://github.com/sqlfluff/sqlfluff/pull/7261) [@peterbud](https://github.com/peterbud)
* Add support for new duckdb lambda syntax [#7256](https://github.com/sqlfluff/sqlfluff/pull/7256) [@stevenlw-porpoise](https://github.com/stevenlw-porpoise)
* refactor: Move Rust parts into their own crates [#7229](https://github.com/sqlfluff/sqlfluff/pull/7229) [@keraion](https://github.com/keraion)
* fix(duckdb): add support for trailing commas in select * rename/exclude/replace commands [#7254](https://github.com/sqlfluff/sqlfluff/pull/7254) [@stevenlw-porpoise](https://github.com/stevenlw-porpoise)
* Resolve rust templating assertions [#7252](https://github.com/sqlfluff/sqlfluff/pull/7252) [@alanmcruickshank](https://github.com/alanmcruickshank)
* TSQL: Remove redundant optional DelimiterGrammar from individual statements [#7231](https://github.com/sqlfluff/sqlfluff/pull/7231) [@peterbud](https://github.com/peterbud)
* Impala: Add INVALIDATE METADATA and REFRESH statements [#7251](https://github.com/sqlfluff/sqlfluff/pull/7251) [@mrebaker](https://github.com/mrebaker)
* T-SQL: Enhance Alter Database with Set Recovery Options [#7241](https://github.com/sqlfluff/sqlfluff/pull/7241) [@CactusCollider](https://github.com/CactusCollider)
* TSQL: Add support for variable assignments in SELECT statements [#7222](https://github.com/sqlfluff/sqlfluff/pull/7222) [@peterbud](https://github.com/peterbud)
* Added alignment_coordinate_space to ALLOWABLE_LAYOUT_CONFIG_KEYS [#7237](https://github.com/sqlfluff/sqlfluff/pull/7237) [@tojnk](https://github.com/tojnk)
* Support aliasing in Snowflake PIVOT clause [#7245](https://github.com/sqlfluff/sqlfluff/pull/7245) [@robert-norberg](https://github.com/robert-norberg)
* Fix util script to update Cargo.lock [#7249](https://github.com/sqlfluff/sqlfluff/pull/7249) [@keraion](https://github.com/keraion)
* Postgres: Implement UTF-8 identifier support [#7242](https://github.com/sqlfluff/sqlfluff/pull/7242) [@adnandaut](https://github.com/adnandaut)
* TSQL: CreateServerRoleSegment [#7201](https://github.com/sqlfluff/sqlfluff/pull/7201) [@piers-williams](https://github.com/piers-williams)
* TSQL: Rework DatatypeSegment [#7200](https://github.com/sqlfluff/sqlfluff/pull/7200) [@peterbud](https://github.com/peterbud)
* Update Datacoves image source in README [#7227](https://github.com/sqlfluff/sqlfluff/pull/7227) [@keraion](https://github.com/keraion)
* Slightly more obvious logging when rust extensions are used [#7226](https://github.com/sqlfluff/sqlfluff/pull/7226) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Lock versions of sqlfluffrs to versions of the main package. [#7218](https://github.com/sqlfluff/sqlfluff/pull/7218) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Improve phrasing of ST11 [#7221](https://github.com/sqlfluff/sqlfluff/pull/7221) [@annebelleo](https://github.com/annebelleo)
* Another pass on logos [#7219](https://github.com/sqlfluff/sqlfluff/pull/7219) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Use distinct upload token for rust package deploy [#7216](https://github.com/sqlfluff/sqlfluff/pull/7216) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Remove checks on Rust release action step [#7215](https://github.com/sqlfluff/sqlfluff/pull/7215) [@alanmcruickshank](https://github.com/alanmcruickshank)
* DuckDB: Add support for COPY TO statement options [#7209](https://github.com/sqlfluff/sqlfluff/pull/7209) [@tvogels01](https://github.com/tvogels01)
* TSQL: Add rule to wrap with BEGIN/END for multi-statement procedures [#7202](https://github.com/sqlfluff/sqlfluff/pull/7202) [@peterbud](https://github.com/peterbud)
* BigQuery: recognize STRUCT and ARRAY data types for CP01/CP05 [#7203](https://github.com/sqlfluff/sqlfluff/pull/7203) [@annebelleo](https://github.com/annebelleo)
* Docs logos [#7213](https://github.com/sqlfluff/sqlfluff/pull/7213) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Clickhouse: Adds support for parametric aggregate functions [#7205](https://github.com/sqlfluff/sqlfluff/pull/7205) [@franloza](https://github.com/franloza)
* TSQL: update OutputClauseSegment to match specification [#7207](https://github.com/sqlfluff/sqlfluff/pull/7207) [@peterbud](https://github.com/peterbud)
* Write an implementation of the lexer in Rust [#7132](https://github.com/sqlfluff/sqlfluff/pull/7132) [@keraion](https://github.com/keraion)
* Disregard CV12 when UNNEST is detected in from_expression_element [#7211](https://github.com/sqlfluff/sqlfluff/pull/7211) [@annebelleo](https://github.com/annebelleo)
* TSQL: Update T-SQL keyword identifier usage [#7191](https://github.com/sqlfluff/sqlfluff/pull/7191) [@peterbud](https://github.com/peterbud)
* Add the option to require implicit indents [#7197](https://github.com/sqlfluff/sqlfluff/pull/7197) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Update dbt CI matrix [#7196](https://github.com/sqlfluff/sqlfluff/pull/7196) [@WittierDinosaur](https://github.com/WittierDinosaur)
* SparkSQL: allow accessing nested array fields for RF01 [#7198](https://github.com/sqlfluff/sqlfluff/pull/7198) [@Ruward](https://github.com/Ruward)

## New Contributors

* [@serl](https://github.com/serl) made their first contribution in [#7297](https://github.com/sqlfluff/sqlfluff/pull/7297)
* [@lynndb0](https://github.com/lynndb0) made their first contribution in [#7316](https://github.com/sqlfluff/sqlfluff/pull/7316)
* [@kyletl](https://github.com/kyletl) made their first contribution in [#7204](https://github.com/sqlfluff/sqlfluff/pull/7204)
* [@piers-williams](https://github.com/piers-williams) made their first contribution in [#7201](https://github.com/sqlfluff/sqlfluff/pull/7201)
* [@adnandaut](https://github.com/adnandaut) made their first contribution in [#7242](https://github.com/sqlfluff/sqlfluff/pull/7242)
* [@robert-norberg](https://github.com/robert-norberg) made their first contribution in [#7245](https://github.com/sqlfluff/sqlfluff/pull/7245)
* [@tojnk](https://github.com/tojnk) made their first contribution in [#7237](https://github.com/sqlfluff/sqlfluff/pull/7237)
* [@CactusCollider](https://github.com/CactusCollider) made their first contribution in [#7241](https://github.com/sqlfluff/sqlfluff/pull/7241)
* [@stevenlw-porpoise](https://github.com/stevenlw-porpoise) made their first contribution in [#7254](https://github.com/sqlfluff/sqlfluff/pull/7254)
* [@Ruward](https://github.com/Ruward) made their first contribution in [#7198](https://github.com/sqlfluff/sqlfluff/pull/7198)
* [@tvogels01](https://github.com/tvogels01) made their first contribution in [#7209](https://github.com/sqlfluff/sqlfluff/pull/7209)

## [4.0.0a3] - 2026-01-14

## Highlights

This is an alpha release of SQLFluff 4.0 to continue verification of the rust portions of the codebase.
In particular to verify the inclusion of a rust parser. Rust support is still in beta, but from this
release, users can install `sqlfluff[rs]` to get the parser and lexer running in rust. Current
implementation does yield noticeable gains on large files and projects - although for small individual
files, the overhead of moving data into rust means that performance is a tiny bit slower.

**We do not recommend that users install this release except for testing and evaluation**.

Big thanks to [@keraion](https://github.com/keraion), who's been leading the way on this effort.

Additionally in this release:

* Several docs improvements
* Dialect improvements for Databricks, Snowflake, DuckDB, TSQL, BigQuery, Postgres & Oracle.

These will be added to the changelog properly in the full 4.0.0 release.

## What’s Changed

* Optimise rust implementation by using sparse representations [#7354](https://github.com/sqlfluff/sqlfluff/pull/7354) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Update .gitattributes to exclude generated Rust code [#7356](https://github.com/sqlfluff/sqlfluff/pull/7356) [@keraion](https://github.com/keraion)
* docs: Update gettingstarted.rst [#7353](https://github.com/sqlfluff/sqlfluff/pull/7353) [@annebelleo](https://github.com/annebelleo)
* Sort reserved keywords in anti_template regex for deterministic output [#7339](https://github.com/sqlfluff/sqlfluff/pull/7339) [@keraion](https://github.com/keraion)
* Initial implementation of the Rust parser [#7342](https://github.com/sqlfluff/sqlfluff/pull/7342) [@keraion](https://github.com/keraion)
* Add INCLUDE and WHERE clause support to T-SQL inline table indexes [#7352](https://github.com/sqlfluff/sqlfluff/pull/7352) [@[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent)](https://github.com/[copilot-swe-agent[bot]](https://github.com/apps/copilot-swe-agent))
* docs: Update tox installation command [#7336](https://github.com/sqlfluff/sqlfluff/pull/7336) [@annebelleo](https://github.com/annebelleo)
* Adds support for associative array of collections in Oracle. [#7330](https://github.com/sqlfluff/sqlfluff/pull/7330) [@joaostorrer](https://github.com/joaostorrer)
* databricks: support for named parameters [#7204](https://github.com/sqlfluff/sqlfluff/pull/7204) [@kyletl](https://github.com/kyletl)
* Adds support for `CREATE SYNONYM`, `DROP SYNONYM` and `ALTER SYNONYM` statements in Oracle. [#7291](https://github.com/sqlfluff/sqlfluff/pull/7291) [@joaostorrer](https://github.com/joaostorrer)
* TSQL: Enhance GROUP BY clause to support T-SQL specific terminators [#7327](https://github.com/sqlfluff/sqlfluff/pull/7327) [@peterbud](https://github.com/peterbud)
* DuckDB - add support for IN operator on strings, lists, and columns [#7273](https://github.com/sqlfluff/sqlfluff/pull/7273) [@stevenlw-porpoise](https://github.com/stevenlw-porpoise)
* Postgres: Add support for composite-value expansion [#7322](https://github.com/sqlfluff/sqlfluff/pull/7322) [@annebelleo](https://github.com/annebelleo)
* TSQL: Change DATASOURCE to DATA_SOURCE in openrowset(bulk...) [#7316](https://github.com/sqlfluff/sqlfluff/pull/7316) [@lynndb0](https://github.com/lynndb0)
* Postgres: Identify type names for `CREATE TYPE` and `ALTER TYPE` [#7314](https://github.com/sqlfluff/sqlfluff/pull/7314) [@annebelleo](https://github.com/annebelleo)
* Postgres: add support for RETURNING clause [#7317](https://github.com/sqlfluff/sqlfluff/pull/7317) [@annebelleo](https://github.com/annebelleo)
* TSQL: add fulltext catalog and openxml plus other fixes [#7311](https://github.com/sqlfluff/sqlfluff/pull/7311) [@nathanthorell](https://github.com/nathanthorell)
* BigQuery: add support for FORMAT clause [#7310](https://github.com/sqlfluff/sqlfluff/pull/7310) [@annebelleo](https://github.com/annebelleo)
* BigQuery: explicitly define data types [#7305](https://github.com/sqlfluff/sqlfluff/pull/7305) [@annebelleo](https://github.com/annebelleo)
* CI: Update macos runners [#7270](https://github.com/sqlfluff/sqlfluff/pull/7270) [@keraion](https://github.com/keraion)
* chore(snowflake): alter dynamic table (un)set delimited values [#7279](https://github.com/sqlfluff/sqlfluff/pull/7279) [@mrlannigan](https://github.com/mrlannigan)
* fix(rebreak): unhandled `NotImplementedError` exception [#7285](https://github.com/sqlfluff/sqlfluff/pull/7285) [@peterbud](https://github.com/peterbud)
* Adds support for `CREATE DATABASE LINK`, `DROP DATABASE LINK` and `ALTER DATABASE LINK` statements in Oracle. [#7284](https://github.com/sqlfluff/sqlfluff/pull/7284) [@joaostorrer](https://github.com/joaostorrer)
* update duckdb FILTER clause to make WHERE keyword optional [#7271](https://github.com/sqlfluff/sqlfluff/pull/7271) [@stevenlw-porpoise](https://github.com/stevenlw-porpoise)
* TSQL: allow special characters in variable and table names [#7262](https://github.com/sqlfluff/sqlfluff/pull/7262) [@peterbud](https://github.com/peterbud)
* Adds support for `ENABLE/DISABLE` clause after constraints in `CREATE TABLE` statements in Oracle. [#7250](https://github.com/sqlfluff/sqlfluff/pull/7250) [@joaostorrer](https://github.com/joaostorrer)
* Fix click version constraint, bumping to 8.3.x [#7297](https://github.com/sqlfluff/sqlfluff/pull/7297) [@serl](https://github.com/serl)
* TSQL: new rule to remove empty batches [#7280](https://github.com/sqlfluff/sqlfluff/pull/7280) [@peterbud](https://github.com/peterbud)
* Docs notes on releasing 4.0 [#7264](https://github.com/sqlfluff/sqlfluff/pull/7264) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add instructions for agents [#7261](https://github.com/sqlfluff/sqlfluff/pull/7261) [@peterbud](https://github.com/peterbud)
* Add support for new duckdb lambda syntax [#7256](https://github.com/sqlfluff/sqlfluff/pull/7256) [@stevenlw-porpoise](https://github.com/stevenlw-porpoise)

## New Contributors

* [@serl](https://github.com/serl) made their first contribution in [#7297](https://github.com/sqlfluff/sqlfluff/pull/7297)
* [@lynndb0](https://github.com/lynndb0) made their first contribution in [#7316](https://github.com/sqlfluff/sqlfluff/pull/7316)
* [@kyletl](https://github.com/kyletl) made their first contribution in [#7204](https://github.com/sqlfluff/sqlfluff/pull/7204)

## [4.0.0a2] - 2025-11-11

## Highlights

This is an alpha release of SQLFluff 4.0 to continue verification of the rust portions of the codebase.
In particular to verify version locking of pypi packages works, and testing users can verify that Rust
is working easily. Rust support is still in beta, but from this release, users can install `sqlfluff[rs]` to
get some of the parser running in rust. Current implementation is not expected to yield significant gains
but we do expect that once mature that it will.

**We do not recommend that users install this release except for testing and evaluation**.

Big thanks to [@keraion](https://github.com/keraion), who's been leading the way on this effort.

Additionally in this release:

* Several rust bugfixes.
* Dialect improvements for Snowflake, DuckDB, TSQL, Impala & Postgres.

These will be added to the changelog properly in the full 4.0.0 release.

## What’s Changed

* refactor: Move Rust parts into their own crates [#7229](https://github.com/sqlfluff/sqlfluff/pull/7229) [@keraion](https://github.com/keraion)
* fix(duckdb): add support for trailing commas in select * rename/exclude/replace commands [#7254](https://github.com/sqlfluff/sqlfluff/pull/7254) [@stevenlw-porpoise](https://github.com/stevenlw-porpoise)
* Resolve rust templating assertions [#7252](https://github.com/sqlfluff/sqlfluff/pull/7252) [@alanmcruickshank](https://github.com/alanmcruickshank)
* TSQL: Remove redundant optional DelimiterGrammar from individual statements [#7231](https://github.com/sqlfluff/sqlfluff/pull/7231) [@peterbud](https://github.com/peterbud)
* Impala: Add INVALIDATE METADATA and REFRESH statements [#7251](https://github.com/sqlfluff/sqlfluff/pull/7251) [@mrebaker](https://github.com/mrebaker)
* T-SQL: Enhance Alter Database with Set Recovery Options [#7241](https://github.com/sqlfluff/sqlfluff/pull/7241) [@CactusCollider](https://github.com/CactusCollider)
* TSQL: Add support for variable assignments in SELECT statements [#7222](https://github.com/sqlfluff/sqlfluff/pull/7222) [@peterbud](https://github.com/peterbud)
* Added alignment_coordinate_space to ALLOWABLE_LAYOUT_CONFIG_KEYS [#7237](https://github.com/sqlfluff/sqlfluff/pull/7237) [@tojnk](https://github.com/tojnk)
* Support aliasing in Snowflake PIVOT clause [#7245](https://github.com/sqlfluff/sqlfluff/pull/7245) [@robert-norberg](https://github.com/robert-norberg)
* Fix util script to update Cargo.lock [#7249](https://github.com/sqlfluff/sqlfluff/pull/7249) [@keraion](https://github.com/keraion)
* Postgres: Implement UTF-8 identifier support [#7242](https://github.com/sqlfluff/sqlfluff/pull/7242) [@adnandaut](https://github.com/adnandaut)
* TSQL: CreateServerRoleSegment [#7201](https://github.com/sqlfluff/sqlfluff/pull/7201) [@piers-williams](https://github.com/piers-williams)
* TSQL: Rework DatatypeSegment [#7200](https://github.com/sqlfluff/sqlfluff/pull/7200) [@peterbud](https://github.com/peterbud)
* Update Datacoves image source in README [#7227](https://github.com/sqlfluff/sqlfluff/pull/7227) [@keraion](https://github.com/keraion)
* Slightly more obvious logging when rust extensions are used [#7226](https://github.com/sqlfluff/sqlfluff/pull/7226) [@alanmcruickshank](https://github.com/alanmcruickshank)

## New Contributors

* [@piers-williams](https://github.com/piers-williams) made their first contribution in [#7201](https://github.com/sqlfluff/sqlfluff/pull/7201)
* [@adnandaut](https://github.com/adnandaut) made their first contribution in [#7242](https://github.com/sqlfluff/sqlfluff/pull/7242)
* [@robert-norberg](https://github.com/robert-norberg) made their first contribution in [#7245](https://github.com/sqlfluff/sqlfluff/pull/7245)
* [@tojnk](https://github.com/tojnk) made their first contribution in [#7237](https://github.com/sqlfluff/sqlfluff/pull/7237)
* [@CactusCollider](https://github.com/CactusCollider) made their first contribution in [#7241](https://github.com/sqlfluff/sqlfluff/pull/7241)
* [@stevenlw-porpoise](https://github.com/stevenlw-porpoise) made their first contribution in [#7254](https://github.com/sqlfluff/sqlfluff/pull/7254)

## [4.0.0a1] - 2025-10-28

## Highlights

This is an alpha release of SQLFluff 4.0 to begin verification of the rust portions of the codebase.
In particular to verify that publishing to pypi works as expected, and that users can install the
package. Rust support is still in beta, but from this release, users can install `sqlfluff[rs]` to
get some of the parser running in rust. Current implementation is not expected to yield significant gains
but we do expect that once mature that it will.

**We do not recommend that users install this release except for testing and evaluation**.

Big thanks to [@keraion](https://github.com/keraion), who's been leading the way on this effort.

Additionally in this release:

* We drop support for dbt 1.4 and older, and include support for dbt1.10.
* We add the capability to force implicit indents.
* Bufixes for CV12 and RF01.
* Dialect improvements for DuckDB, Clickhouse, TSQL & SparkSQL.

These will be added to the changelog properly in the full 4.0.0 release.

## What’s Changed

* Lock versions of sqlfluffrs to versions of the main package. [#7218](https://github.com/sqlfluff/sqlfluff/pull/7218) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Improve phrasing of ST11 [#7221](https://github.com/sqlfluff/sqlfluff/pull/7221) [@annebelleo](https://github.com/annebelleo)
* Another pass on logos [#7219](https://github.com/sqlfluff/sqlfluff/pull/7219) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Use distinct upload token for rust package deploy [#7216](https://github.com/sqlfluff/sqlfluff/pull/7216) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Remove checks on Rust release action step [#7215](https://github.com/sqlfluff/sqlfluff/pull/7215) [@alanmcruickshank](https://github.com/alanmcruickshank)
* DuckDB: Add support for COPY TO statement options [#7209](https://github.com/sqlfluff/sqlfluff/pull/7209) [@tvogels01](https://github.com/tvogels01)
* TSQL: Add rule to wrap with BEGIN/END for multi-statement procedures [#7202](https://github.com/sqlfluff/sqlfluff/pull/7202) [@peterbud](https://github.com/peterbud)
* BigQuery: recognize STRUCT and ARRAY data types for CP01/CP05 [#7203](https://github.com/sqlfluff/sqlfluff/pull/7203) [@annebelleo](https://github.com/annebelleo)
* Docs logos [#7213](https://github.com/sqlfluff/sqlfluff/pull/7213) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Clickhouse: Adds support for parametric aggregate functions [#7205](https://github.com/sqlfluff/sqlfluff/pull/7205) [@franloza](https://github.com/franloza)
* TSQL: update OutputClauseSegment to match specification [#7207](https://github.com/sqlfluff/sqlfluff/pull/7207) [@peterbud](https://github.com/peterbud)
* Write an implementation of the lexer in Rust [#7132](https://github.com/sqlfluff/sqlfluff/pull/7132) [@keraion](https://github.com/keraion)
* Disregard CV12 when UNNEST is detected in from_expression_element [#7211](https://github.com/sqlfluff/sqlfluff/pull/7211) [@annebelleo](https://github.com/annebelleo)
* TSQL: Update T-SQL keyword identifier usage [#7191](https://github.com/sqlfluff/sqlfluff/pull/7191) [@peterbud](https://github.com/peterbud)
* Add the option to require implicit indents [#7197](https://github.com/sqlfluff/sqlfluff/pull/7197) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Update dbt CI matrix [#7196](https://github.com/sqlfluff/sqlfluff/pull/7196) [@WittierDinosaur](https://github.com/WittierDinosaur)
* SparkSQL: allow accessing nested array fields for RF01 [#7198](https://github.com/sqlfluff/sqlfluff/pull/7198) [@Ruward](https://github.com/Ruward)


## New Contributors
* [@Ruward](https://github.com/Ruward) made their first contribution in [#7198](https://github.com/sqlfluff/sqlfluff/pull/7198)
* [@tvogels01](https://github.com/tvogels01) made their first contribution in [#7209](https://github.com/sqlfluff/sqlfluff/pull/7209)

## [3.5.0] - 2025-10-18

## Highlights

* Rule AM09: Handle ambiguous LIMIT/OFFSET without ORDER BY (non-deterministic results)
* Rule ST12: Handle consecutive semicolons
* Lots of dialect improvements
* Lots of bugfixes

This release has *95* contributions in it!

Also, welcome to the **twenty three** new contributors! Thanks for your contributions!

## What’s Changed

* MySQL/MariaDB: Define Index Hints and Select Partitions as PostTableExpressionGrammar instead of FromClauseTerminatorGrammar [#7195](https://github.com/sqlfluff/sqlfluff/pull/7195) [@franloza](https://github.com/franloza)
* Databricks: Add "use schema"/ "use catalog" permission for grants [#7186](https://github.com/sqlfluff/sqlfluff/pull/7186) [@VictorAtIfInsurance](https://github.com/VictorAtIfInsurance)
* Databricks: Adds support for ALTER TABLE ADD COLUMN [#7187](https://github.com/sqlfluff/sqlfluff/pull/7187) [@franloza](https://github.com/franloza)
* BigQuery: allow multiple aliases in FROM for RF01 [#7188](https://github.com/sqlfluff/sqlfluff/pull/7188) [@annebelleo](https://github.com/annebelleo)
* [DATABRICKS] add 'UNSET/SET TAG ON' grammar sequence [#7190](https://github.com/sqlfluff/sqlfluff/pull/7190) [@VictorAtIfInsurance](https://github.com/VictorAtIfInsurance)
* Redshift: Adds EXCEPT set operator support [#7184](https://github.com/sqlfluff/sqlfluff/pull/7184) [@franloza](https://github.com/franloza)
* BigQuery: allow pipe syntax in CTEs [#7180](https://github.com/sqlfluff/sqlfluff/pull/7180) [@annebelleo](https://github.com/annebelleo)
* MySQL/MariaDB: Support column list in derived table alias [#7179](https://github.com/sqlfluff/sqlfluff/pull/7179) [@keraion](https://github.com/keraion)
* Logo Updates [#7181](https://github.com/sqlfluff/sqlfluff/pull/7181) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add support for FlinkSQL SET statements [#7175](https://github.com/sqlfluff/sqlfluff/pull/7175) [@SakuraSound](https://github.com/SakuraSound)
* Correct comment name in BigQuery test [#7174](https://github.com/sqlfluff/sqlfluff/pull/7174) [@annebelleo](https://github.com/annebelleo)
* Snowflake: add `ALTER DYNAMIC TABLE` support [#7176](https://github.com/sqlfluff/sqlfluff/pull/7176) [@keraion](https://github.com/keraion)
* AL09: fix aliases without spaces after column name [#7173](https://github.com/sqlfluff/sqlfluff/pull/7173) [@keraion](https://github.com/keraion)
* LT01: Fix alias alignment with templates [#7088](https://github.com/sqlfluff/sqlfluff/pull/7088) [@jorenby](https://github.com/jorenby)
* Athena: Adds Athena-specific ALTER TABLE statement  [#7170](https://github.com/sqlfluff/sqlfluff/pull/7170) [@franloza](https://github.com/franloza)
* bigquery: fix `escape_replacements` control character value [#7165](https://github.com/sqlfluff/sqlfluff/pull/7165) [@keraion](https://github.com/keraion)
* TSQL: Support Computed Columns in Table Variables [#7167](https://github.com/sqlfluff/sqlfluff/pull/7167) [@keraion](https://github.com/keraion)
* cli: support `.sqlfluffignore` when using `stdin-filename` [#7168](https://github.com/sqlfluff/sqlfluff/pull/7168) [@keraion](https://github.com/keraion)
* Add support for PostgreSQL OPERATOR() syntax [#7163](https://github.com/sqlfluff/sqlfluff/pull/7163) [@G26karthik](https://github.com/G26karthik)
* SET LANGUAGE statement segment added to tsql dialect. [#7161](https://github.com/sqlfluff/sqlfluff/pull/7161) [@vasiliyk](https://github.com/vasiliyk)
* Add new check for ambiguous`LIMIT` or `OFFSET` without `ORDER BY` (non-deterministic results) [#6749](https://github.com/sqlfluff/sqlfluff/pull/6749) [@d33bs](https://github.com/d33bs)
* TSQL: Refactor cursor statements [#7130](https://github.com/sqlfluff/sqlfluff/pull/7130) [@peterbud](https://github.com/peterbud)
* TSQL: Allow consecutive semicolons & add rule ST12 (warn and fix) [#7094](https://github.com/sqlfluff/sqlfluff/pull/7094) [@axellpadilla](https://github.com/axellpadilla)
* Clickhouse dialect: add CREATE USER new_user IDENTIFIED BY 'secret'; [#7158](https://github.com/sqlfluff/sqlfluff/pull/7158) [@LeviticusNelson](https://github.com/LeviticusNelson)
* MariaDB: Adds OR REPLACE clause support for CREATE PROCEDURE and CREATE FUNCTION [#7148](https://github.com/sqlfluff/sqlfluff/pull/7148) [@franloza](https://github.com/franloza)
* Fix typo [#7151](https://github.com/sqlfluff/sqlfluff/pull/7151) [@matthiasbeyer](https://github.com/matthiasbeyer)
* postgres: Add `DROP COLLATION` statement [#7143](https://github.com/sqlfluff/sqlfluff/pull/7143) [@keraion](https://github.com/keraion)
* oracle: Support `COLUMN_VALUE` as a bare function [#7144](https://github.com/sqlfluff/sqlfluff/pull/7144) [@keraion](https://github.com/keraion)
* MySQL: Allow if not exists in create procedure [#7133](https://github.com/sqlfluff/sqlfluff/pull/7133) [@Enterprize1](https://github.com/Enterprize1)
* oracle: Add support for utf8 identifiers [#7145](https://github.com/sqlfluff/sqlfluff/pull/7145) [@keraion](https://github.com/keraion)
* CV11: Ignore trino and athena dialects [#7146](https://github.com/sqlfluff/sqlfluff/pull/7146) [@keraion](https://github.com/keraion)
* fix[sparksql]: Add support for INSERT INTO REPLACE WHERE/USING statements [#7147](https://github.com/sqlfluff/sqlfluff/pull/7147) [@KikeSenpai](https://github.com/KikeSenpai)
* Per Issue 5567 update _common_directives_for_xml to AnyNumberOf (they… [#7139](https://github.com/sqlfluff/sqlfluff/pull/7139) [@stephen-zabel-q2](https://github.com/stephen-zabel-q2)
* extend databricks COMMENT ON to include columns [#7140](https://github.com/sqlfluff/sqlfluff/pull/7140) [@VictorAtIfInsurance](https://github.com/VictorAtIfInsurance)
* Streamline release commands [#7005](https://github.com/sqlfluff/sqlfluff/pull/7005) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Fix false positive CV05 detection for T-SQL variable assignments in SELECT statements [#7134](https://github.com/sqlfluff/sqlfluff/pull/7134) [@danparizher](https://github.com/danparizher)
* Add `partitioned by` and `cluster by` segments to SparkSQL Create view statement [#7137](https://github.com/sqlfluff/sqlfluff/pull/7137) [@KikeSenpai](https://github.com/KikeSenpai)
* Mariadb: Enhance CreateIndex Statement [#7127](https://github.com/sqlfluff/sqlfluff/pull/7127) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Snowflake: Support warehouse resource constraints [#7128](https://github.com/sqlfluff/sqlfluff/pull/7128) [@WittierDinosaur](https://github.com/WittierDinosaur)
* TSQL: Rework batch and statement handling  [#7113](https://github.com/sqlfluff/sqlfluff/pull/7113) [@peterbud](https://github.com/peterbud)
* fix: allow `STORING` segment in BigQuery `CREATE VECTOR INDEX` [#7119](https://github.com/sqlfluff/sqlfluff/pull/7119) [@agkphysics](https://github.com/agkphysics)
* Support brackets in CASE statement condition [#7122](https://github.com/sqlfluff/sqlfluff/pull/7122) [@adam-carruthers](https://github.com/adam-carruthers)
* Redshift: Adds NONATOMIC clause support for CREATE PROCEDURE [#7123](https://github.com/sqlfluff/sqlfluff/pull/7123) [@franloza](https://github.com/franloza)
* chore: rename files in trino to comment on [#7125](https://github.com/sqlfluff/sqlfluff/pull/7125) [@benfdking](https://github.com/benfdking)
* Fix mypy error in nested_combine call [#7126](https://github.com/sqlfluff/sqlfluff/pull/7126) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: Add support for pg_trgm similarity operators [#7086](https://github.com/sqlfluff/sqlfluff/pull/7086) [@franloza](https://github.com/franloza)
* Resolve unused CTE bug [#7095](https://github.com/sqlfluff/sqlfluff/pull/7095) [@reteps](https://github.com/reteps)
* Postgres: Fix parse failure on VARIADIC function calls with named parameters [#7115](https://github.com/sqlfluff/sqlfluff/pull/7115) [@franloza](https://github.com/franloza)
* Postgres: Support text search configuration statements [#7117](https://github.com/sqlfluff/sqlfluff/pull/7117) [@franloza](https://github.com/franloza)
* Add support for T-SQL binary constants notation (0x, 0xAE, etc.) [#7112](https://github.com/sqlfluff/sqlfluff/pull/7112) [@viblo-majority](https://github.com/viblo-majority)
* ClickHouse: Add support for DROP PARTITION and REPLACE PARTITION [#7111](https://github.com/sqlfluff/sqlfluff/pull/7111) [@yuukikuno](https://github.com/yuukikuno)
* Snowflake: add multi_line toggle on csv type copy into <table> [#7107](https://github.com/sqlfluff/sqlfluff/pull/7107) [@julianahrens](https://github.com/julianahrens)
* Postgres: Fix dialect to allow CTEs in COPY [#7085](https://github.com/sqlfluff/sqlfluff/pull/7085) [@franloza](https://github.com/franloza)
* feat(snowflake): Snowflake Scripting IF statement support to dialect [#7050](https://github.com/sqlfluff/sqlfluff/pull/7050) [@JakeNHelfrich](https://github.com/JakeNHelfrich)
* Cancel outdated CI builds to save resources [#7078](https://github.com/sqlfluff/sqlfluff/pull/7078) [@saulotoledo](https://github.com/saulotoledo)
* feat(snowflake): Snowflake Scripting RAISE statement support to dialect [#7051](https://github.com/sqlfluff/sqlfluff/pull/7051) [@JakeNHelfrich](https://github.com/JakeNHelfrich)
* Oracle: Fix nested CASE expression parsing in SELECT statements [#7076](https://github.com/sqlfluff/sqlfluff/pull/7076) [@saulotoledo](https://github.com/saulotoledo)
* Oracle: Fix BULK COLLECT INTO parsing in SELECT statements [#7077](https://github.com/sqlfluff/sqlfluff/pull/7077) [@saulotoledo](https://github.com/saulotoledo)
* Snowflake: Relax `DELTA` to non-reserved keyword [#7031](https://github.com/sqlfluff/sqlfluff/pull/7031) [@keraion](https://github.com/keraion)
* Oracle: Add basic support for `ALTER INDEX` statements [#7046](https://github.com/sqlfluff/sqlfluff/pull/7046) [@saulotoledo](https://github.com/saulotoledo)
* Oracle: Add EXECUTE IMMEDIATE statement support [#7048](https://github.com/sqlfluff/sqlfluff/pull/7048) [@saulotoledo](https://github.com/saulotoledo)
* Oracle: Add indent rules for basic control structures [#7058](https://github.com/sqlfluff/sqlfluff/pull/7058) [@saulotoledo](https://github.com/saulotoledo)
* Oracle: Add support for ** (power) and MOD operators in expressions [#7061](https://github.com/sqlfluff/sqlfluff/pull/7061) [@saulotoledo](https://github.com/saulotoledo)
* Oracle: Indent multiline PL/SQL after IS/AS keywords [#7065](https://github.com/sqlfluff/sqlfluff/pull/7065) [@saulotoledo](https://github.com/saulotoledo)
* feat(sparksql): add create view clauses [#7056](https://github.com/sqlfluff/sqlfluff/pull/7056) [@HermanPlay](https://github.com/HermanPlay)
* dbt templater: Handle multiprocessing with subdirectory projects [#7029](https://github.com/sqlfluff/sqlfluff/pull/7029) [@keraion](https://github.com/keraion)
* LT15: Handle newlines that exists in templated areas [#7032](https://github.com/sqlfluff/sqlfluff/pull/7032) [@keraion](https://github.com/keraion)
* Snowflake: Add support for `SELECT INTO` [#7033](https://github.com/sqlfluff/sqlfluff/pull/7033) [@keraion](https://github.com/keraion)
* ANSI: Update `frame_clause` to support all `interval_expressions` [#7034](https://github.com/sqlfluff/sqlfluff/pull/7034) [@keraion](https://github.com/keraion)
* Snowflake: Support `CREATE NETWORK RULE` statement [#7035](https://github.com/sqlfluff/sqlfluff/pull/7035) [@keraion](https://github.com/keraion)
* CV06: Skip non-semicolon terminators [#7054](https://github.com/sqlfluff/sqlfluff/pull/7054) [@saulotoledo](https://github.com/saulotoledo)
* Oracle: Fix assignment operator (:=) parsing [#7067](https://github.com/sqlfluff/sqlfluff/pull/7067) [@saulotoledo](https://github.com/saulotoledo)
* SQLite: Fix WHEN and BEGIN/END indentation [#7068](https://github.com/sqlfluff/sqlfluff/pull/7068) [@saulotoledo](https://github.com/saulotoledo)
* Oracle: Add indentation support for DECLARE block contents [#7070](https://github.com/sqlfluff/sqlfluff/pull/7070) [@saulotoledo](https://github.com/saulotoledo)
* Adds Redshift `CREATE DATABASE` syntax [#7055](https://github.com/sqlfluff/sqlfluff/pull/7055) [@manmartgarc](https://github.com/manmartgarc)
* fix confusion between "toml" and "tomli" [#7059](https://github.com/sqlfluff/sqlfluff/pull/7059) [@a-detiste](https://github.com/a-detiste)
* Oracle: Add support for DEFAULT sequence.NEXTVAL in column definitions [#7047](https://github.com/sqlfluff/sqlfluff/pull/7047) [@saulotoledo](https://github.com/saulotoledo)
* Oracle: Support `ALTER TABLE ... RENAME CONSTRAINT` [#7045](https://github.com/sqlfluff/sqlfluff/pull/7045) [@saulotoledo](https://github.com/saulotoledo)
* Change "semicolon" for "colon" for subsections delimiter in setting_configuration.rst [#7040](https://github.com/sqlfluff/sqlfluff/pull/7040) [@seigneur101](https://github.com/seigneur101)
* Databricks/SparkSQL: Handle DDL `CLUSTER BY` clause [#7021](https://github.com/sqlfluff/sqlfluff/pull/7021) [@keraion](https://github.com/keraion)
* ST09: Handle mixed quoted table aliases [#7017](https://github.com/sqlfluff/sqlfluff/pull/7017) [@keraion](https://github.com/keraion)
* Oracle: Support multiple `EXCEPTION WHEN` clauses [#7018](https://github.com/sqlfluff/sqlfluff/pull/7018) [@keraion](https://github.com/keraion)
* Snowflake: Support `SET tuple` with a single expression [#7019](https://github.com/sqlfluff/sqlfluff/pull/7019) [@keraion](https://github.com/keraion)
* MySQL/MariaDB: Support `INVISIBLE/VISIBLE` column constraints [#7020](https://github.com/sqlfluff/sqlfluff/pull/7020) [@keraion](https://github.com/keraion)
* Redshift: Add `ENCODE` for `ALTER TABLE ADD COLUMN` [#7022](https://github.com/sqlfluff/sqlfluff/pull/7022) [@keraion](https://github.com/keraion)
* MySQL: Support `ALTER COLUMN` clause [#7026](https://github.com/sqlfluff/sqlfluff/pull/7026) [@keraion](https://github.com/keraion)
* Databricks/Spark: Simplify and handle order of `column_properties` [#7027](https://github.com/sqlfluff/sqlfluff/pull/7027) [@keraion](https://github.com/keraion)
* Add support for RENAME in ALTER FOREIGN TABLE in Postgres [#7028](https://github.com/sqlfluff/sqlfluff/pull/7028) [@Singletoned](https://github.com/Singletoned)
* In User Mapping ensure that PUBLIC doesn't get parsed as an identifier [#7025](https://github.com/sqlfluff/sqlfluff/pull/7025) [@Singletoned](https://github.com/Singletoned)
* Oracle: Add `RELIES_ON` and `POLYMORPHIC` keywords [#7015](https://github.com/sqlfluff/sqlfluff/pull/7015) [@keraion](https://github.com/keraion)
* Postgres: Fix false positives RF01 on CREATE/ALTER POLICY statements [#7012](https://github.com/sqlfluff/sqlfluff/pull/7012) [@franloza](https://github.com/franloza)
* Postgres: Fix dialect to properly trigger RF04 for column names [#7006](https://github.com/sqlfluff/sqlfluff/pull/7006) [@franloza](https://github.com/franloza)
* LT14: Ignore keywords in pipe operators [#7009](https://github.com/sqlfluff/sqlfluff/pull/7009) [@keraion](https://github.com/keraion)
* Snowflake: fix parsing `LIMIT` when not a limit clause [#7010](https://github.com/sqlfluff/sqlfluff/pull/7010) [@keraion](https://github.com/keraion)
* Trino: support map data type [#7008](https://github.com/sqlfluff/sqlfluff/pull/7008) [@ykicisk](https://github.com/ykicisk)


## New Contributors
* [@Singletoned](https://github.com/Singletoned) made their first contribution in [#7025](https://github.com/sqlfluff/sqlfluff/pull/7025)
* [@seigneur101](https://github.com/seigneur101) made their first contribution in [#7040](https://github.com/sqlfluff/sqlfluff/pull/7040)
* [@saulotoledo](https://github.com/saulotoledo) made their first contribution in [#7045](https://github.com/sqlfluff/sqlfluff/pull/7045)
* [@a-detiste](https://github.com/a-detiste) made their first contribution in [#7059](https://github.com/sqlfluff/sqlfluff/pull/7059)
* [@manmartgarc](https://github.com/manmartgarc) made their first contribution in [#7055](https://github.com/sqlfluff/sqlfluff/pull/7055)
* [@HermanPlay](https://github.com/HermanPlay) made their first contribution in [#7056](https://github.com/sqlfluff/sqlfluff/pull/7056)
* [@JakeNHelfrich](https://github.com/JakeNHelfrich) made their first contribution in [#7051](https://github.com/sqlfluff/sqlfluff/pull/7051)
* [@julianahrens](https://github.com/julianahrens) made their first contribution in [#7107](https://github.com/sqlfluff/sqlfluff/pull/7107)
* [@yuukikuno](https://github.com/yuukikuno) made their first contribution in [#7111](https://github.com/sqlfluff/sqlfluff/pull/7111)
* [@viblo-majority](https://github.com/viblo-majority) made their first contribution in [#7112](https://github.com/sqlfluff/sqlfluff/pull/7112)
* [@adam-carruthers](https://github.com/adam-carruthers) made their first contribution in [#7122](https://github.com/sqlfluff/sqlfluff/pull/7122)
* [@agkphysics](https://github.com/agkphysics) made their first contribution in [#7119](https://github.com/sqlfluff/sqlfluff/pull/7119)
* [@stephen-zabel-q2](https://github.com/stephen-zabel-q2) made their first contribution in [#7139](https://github.com/sqlfluff/sqlfluff/pull/7139)
* [@Enterprize1](https://github.com/Enterprize1) made their first contribution in [#7133](https://github.com/sqlfluff/sqlfluff/pull/7133)
* [@matthiasbeyer](https://github.com/matthiasbeyer) made their first contribution in [#7151](https://github.com/sqlfluff/sqlfluff/pull/7151)
* [@LeviticusNelson](https://github.com/LeviticusNelson) made their first contribution in [#7158](https://github.com/sqlfluff/sqlfluff/pull/7158)
* [@axellpadilla](https://github.com/axellpadilla) made their first contribution in [#7094](https://github.com/sqlfluff/sqlfluff/pull/7094)
* [@d33bs](https://github.com/d33bs) made their first contribution in [#6749](https://github.com/sqlfluff/sqlfluff/pull/6749)
* [@vasiliyk](https://github.com/vasiliyk) made their first contribution in [#7161](https://github.com/sqlfluff/sqlfluff/pull/7161)
* [@G26karthik](https://github.com/G26karthik) made their first contribution in [#7163](https://github.com/sqlfluff/sqlfluff/pull/7163)
* [@jorenby](https://github.com/jorenby) made their first contribution in [#7088](https://github.com/sqlfluff/sqlfluff/pull/7088)
* [@annebelleo](https://github.com/annebelleo) made their first contribution in [#7174](https://github.com/sqlfluff/sqlfluff/pull/7174)
* [@SakuraSound](https://github.com/SakuraSound) made their first contribution in [#7175](https://github.com/sqlfluff/sqlfluff/pull/7175)

## [3.4.2] - 2025-07-11

## Highlights

* This release adds support for two new dialects: _Apache Doris_ and _FlinkSQL_.
* It also has several CLI improvements, Dialect Improvements, and bugfixes

This release has *25* contributions in it!

Also, welcome to the **five** new contributors! Thanks for your contributions!

## What’s Changed

* Postgres: Fix VARIADIC function call parsing [#7002](https://github.com/sqlfluff/sqlfluff/pull/7002) [@franloza](https://github.com/franloza)
* Postgres: Add IS JSON syntax support [#7001](https://github.com/sqlfluff/sqlfluff/pull/7001) [@franloza](https://github.com/franloza)
* feat(databricks): add support for single-line magics [#6999](https://github.com/sqlfluff/sqlfluff/pull/6999) [@phant0mw0lf](https://github.com/phant0mw0lf)
* Trino: support ALTER TABLE [#6996](https://github.com/sqlfluff/sqlfluff/pull/6996) [@ykicisk](https://github.com/ykicisk)
* Snowflake: Support UNION (ALL) BY NAME [#6994](https://github.com/sqlfluff/sqlfluff/pull/6994) [@WittierDinosaur](https://github.com/WittierDinosaur)
* [#6522] FlinkSQL Dialect Implementation [#6985](https://github.com/sqlfluff/sqlfluff/pull/6985) [@kalanyuz](https://github.com/kalanyuz)
* Tsql align alias when using equal operator [#6786](https://github.com/sqlfluff/sqlfluff/pull/6786) [@IngerMathilde](https://github.com/IngerMathilde)
* TSQL: Rework the execute statement block to latest specs [#6953](https://github.com/sqlfluff/sqlfluff/pull/6953) [@peterbud](https://github.com/peterbud)
* Add Apache Doris SQL dialect support to SQLFluff [#6979](https://github.com/sqlfluff/sqlfluff/pull/6979) [@morningman](https://github.com/morningman)
* ST05: Support dialects that use WITH, INSERT, SELECT order [#6982](https://github.com/sqlfluff/sqlfluff/pull/6982) [@keraion](https://github.com/keraion)
* CV12 and AL05: Prevent AL05 from deleting rewritten CV12 references [#6981](https://github.com/sqlfluff/sqlfluff/pull/6981) [@keraion](https://github.com/keraion)
* DuckDB: add support for additional star expressions [#6977](https://github.com/sqlfluff/sqlfluff/pull/6977) [@keraion](https://github.com/keraion)
* CLI: Add support for the `NO_COLOR` environment variable [#6976](https://github.com/sqlfluff/sqlfluff/pull/6976) [@keraion](https://github.com/keraion)
* SQLite: Make `ACTION` a non-reserved keyword [#6970](https://github.com/sqlfluff/sqlfluff/pull/6970) [@keraion](https://github.com/keraion)
* Snowflake: fix collate grammar with aliases [#6967](https://github.com/sqlfluff/sqlfluff/pull/6967) [@keraion](https://github.com/keraion)
* Adds support for `json_object` syntax in Oracle. [#6973](https://github.com/sqlfluff/sqlfluff/pull/6973) [@joaostorrer](https://github.com/joaostorrer)
* Upgrade OverlapsClauseSegment [#6964](https://github.com/sqlfluff/sqlfluff/pull/6964) [@kkozhakin](https://github.com/kkozhakin)
* ANSI: Support CTEs in Merge [#6972](https://github.com/sqlfluff/sqlfluff/pull/6972) [@NormallyGaussian](https://github.com/NormallyGaussian)
* Fix ST09 rule not detecting violations in Jinja templated SQL [#6958](https://github.com/sqlfluff/sqlfluff/pull/6958) [@kang8](https://github.com/kang8)
* MariaDB: Allow CTEs in `INSERT` statements [#6955](https://github.com/sqlfluff/sqlfluff/pull/6955) [@keraion](https://github.com/keraion)
* AliasInfo: handle quotes and special aliases in rules [#6954](https://github.com/sqlfluff/sqlfluff/pull/6954) [@keraion](https://github.com/keraion)
* API: prioritize configuration file's dialect [#6951](https://github.com/sqlfluff/sqlfluff/pull/6951) [@keraion](https://github.com/keraion)
* Tsql add alter constraint if exists [#6957](https://github.com/sqlfluff/sqlfluff/pull/6957) [@IngerMathilde](https://github.com/IngerMathilde)
* TSQL: add support for extended Unicode characters in identifiers [#6952](https://github.com/sqlfluff/sqlfluff/pull/6952) [@peterbud](https://github.com/peterbud)
* TSQL: Add support for CREATE TABLE GRAPH statements [#6948](https://github.com/sqlfluff/sqlfluff/pull/6948) [@peterbud](https://github.com/peterbud)


## New Contributors
* [@peterbud](https://github.com/peterbud) made their first contribution in [#6948](https://github.com/sqlfluff/sqlfluff/pull/6948)
* [@IngerMathilde](https://github.com/IngerMathilde) made their first contribution in [#6957](https://github.com/sqlfluff/sqlfluff/pull/6957)
* [@morningman](https://github.com/morningman) made their first contribution in [#6979](https://github.com/sqlfluff/sqlfluff/pull/6979)
* [@kalanyuz](https://github.com/kalanyuz) made their first contribution in [#6985](https://github.com/sqlfluff/sqlfluff/pull/6985)
* [@phant0mw0lf](https://github.com/phant0mw0lf) made their first contribution in [#6999](https://github.com/sqlfluff/sqlfluff/pull/6999)
* [@franloza](https://github.com/franloza) made their first contribution in [#7001](https://github.com/sqlfluff/sqlfluff/pull/7001)

## [3.4.1] - 2025-06-13

## Highlights

* This is primarily a bugfix, rule enhancement, and dialect enhancement release.
* We also have done some light refactoring of the internal codebase.

This release has *80* contributions in it!

Also, welcome to the **fourteen** new contributors! Thanks for your contributions!

## What’s Changed

* Adds support for `RETURNING INTO` clause in `INSERT`, `UPDATE`, `DELETE` and `MERGE` statements in Oracle. [#6941](https://github.com/sqlfluff/sqlfluff/pull/6941) [@joaostorrer](https://github.com/joaostorrer)
* converted large_file_skip_byte_limit value to integer before comparison, fixes Issue #6847 [#6848](https://github.com/sqlfluff/sqlfluff/pull/6848) [@M-van-alten-BW](https://github.com/M-van-alten-BW)
* Feat: Support explode in sparksql lateral clauses [#6875](https://github.com/sqlfluff/sqlfluff/pull/6875) [@ShaneMazur](https://github.com/ShaneMazur)
* Trino: Support for INSERT, COMMIT, ROLLBACK and SET SESSION statements [#6928](https://github.com/sqlfluff/sqlfluff/pull/6928) [@ykicisk](https://github.com/ykicisk)
* feat(redshift): add support for ALTER TABLE SET LOCATION syntax [#6936](https://github.com/sqlfluff/sqlfluff/pull/6936) [@studansp](https://github.com/studansp)
* TSQL: fix `USER` (bare function) unparsable [#6935](https://github.com/sqlfluff/sqlfluff/pull/6935) [@keen85](https://github.com/keen85)
* TSQL: add support for `SECURITY POLICY` (`CREATE, ALTER, DROP`) [#6937](https://github.com/sqlfluff/sqlfluff/pull/6937) [@keen85](https://github.com/keen85)
* CI: update coverage paths for C:\ directory [#6938](https://github.com/sqlfluff/sqlfluff/pull/6938) [@keraion](https://github.com/keraion)
* Adds support for column list after table name in COLLECT STATISTICS [#6896](https://github.com/sqlfluff/sqlfluff/pull/6896) [@thomascjohnson](https://github.com/thomascjohnson)
* Adds support for trigger predicates in `IF` statements and `:NEW.` variables in assignment statements in Oracle. [#6930](https://github.com/sqlfluff/sqlfluff/pull/6930) [@joaostorrer](https://github.com/joaostorrer)
* Adds support for `<=>` operator in MySQL. [#6929](https://github.com/sqlfluff/sqlfluff/pull/6929) [@joaostorrer](https://github.com/joaostorrer)
* CLI: Read inline configurations when using `--stdin-filename` [#6900](https://github.com/sqlfluff/sqlfluff/pull/6900) [@keraion](https://github.com/keraion)
* Refactor Bracketed [#6827](https://github.com/sqlfluff/sqlfluff/pull/6827) [@WittierDinosaur](https://github.com/WittierDinosaur)
* cli: Enable `--disregard-sqlfluffignores` for `fix` and `format` [#6885](https://github.com/sqlfluff/sqlfluff/pull/6885) [@keraion](https://github.com/keraion)
* Improves support for `SET` statements in MySQL. [#6922](https://github.com/sqlfluff/sqlfluff/pull/6922) [@joaostorrer](https://github.com/joaostorrer)
* RF01: Fix quoted object references with dots [#6923](https://github.com/sqlfluff/sqlfluff/pull/6923) [@keraion](https://github.com/keraion)
* LT14: Add exclusion configuration option [#6909](https://github.com/sqlfluff/sqlfluff/pull/6909) [@keraion](https://github.com/keraion)
* Duckdb: Support double equals comparison [#6924](https://github.com/sqlfluff/sqlfluff/pull/6924) [@keraion](https://github.com/keraion)
* Fix mypy 1.16 issues [#6920](https://github.com/sqlfluff/sqlfluff/pull/6920) [@keraion](https://github.com/keraion)
* Databricks: Prevent parsing error when reading from a streaming file [#6910](https://github.com/sqlfluff/sqlfluff/pull/6910) [@cpwithers](https://github.com/cpwithers)
* dbup style variables into placeholder templater [#6852](https://github.com/sqlfluff/sqlfluff/pull/6852) [@dreik](https://github.com/dreik)
* Postgres: Add support for session authorization [#6903](https://github.com/sqlfluff/sqlfluff/pull/6903) [@pierrand](https://github.com/pierrand)
* Redshift: Fix documentation link [#6901](https://github.com/sqlfluff/sqlfluff/pull/6901) [@joaonunesk](https://github.com/joaonunesk)
* ST05: Ignore table_expressions that aren't bracketed [#6883](https://github.com/sqlfluff/sqlfluff/pull/6883) [@keraion](https://github.com/keraion)
* Pin to Click < 8.3.0 [#6892](https://github.com/sqlfluff/sqlfluff/pull/6892) [@wyardley](https://github.com/wyardley)
* Fix RawFileSlice idx and tags in lexer_test [#6890](https://github.com/sqlfluff/sqlfluff/pull/6890) [@keraion](https://github.com/keraion)
* CV12: fix assertion on bracketed join [#6898](https://github.com/sqlfluff/sqlfluff/pull/6898) [@keraion](https://github.com/keraion)
* Redshift: Add support for Kafka external schema [#6899](https://github.com/sqlfluff/sqlfluff/pull/6899) [@pierrand](https://github.com/pierrand)
* Adds support for variadic declarations in Postgres. [#6887](https://github.com/sqlfluff/sqlfluff/pull/6887) [@joaostorrer](https://github.com/joaostorrer)
* Adds support for Teradata CREATE TABLE with MAP option [#6895](https://github.com/sqlfluff/sqlfluff/pull/6895) [@thomascjohnson](https://github.com/thomascjohnson)
* MySQL: Add collate expressions [#6886](https://github.com/sqlfluff/sqlfluff/pull/6886) [@keraion](https://github.com/keraion)
* Add support for PRIVATE MATERIALIZED VIEW syntax to databricks dialect [#6882](https://github.com/sqlfluff/sqlfluff/pull/6882) [@TheCleric](https://github.com/TheCleric)
* CI: Ignore mypy call-arg for CliRunner mix_stderr [#6884](https://github.com/sqlfluff/sqlfluff/pull/6884) [@keraion](https://github.com/keraion)
* Postgres / Redshift: Add support for prepared statement [#6874](https://github.com/sqlfluff/sqlfluff/pull/6874) [@pierrand](https://github.com/pierrand)
* Add support for Snowflake `LOAD_UNCERTAIN_FILES` [#6879](https://github.com/sqlfluff/sqlfluff/pull/6879) [@mxr](https://github.com/mxr)
* Update the Dockerfile to use Python 3.12 [#6876](https://github.com/sqlfluff/sqlfluff/pull/6876) [@keraion](https://github.com/keraion)
* TSQL: Support named windows [#6869](https://github.com/sqlfluff/sqlfluff/pull/6869) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: Support Security Label [#6868](https://github.com/sqlfluff/sqlfluff/pull/6868) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Bigquery: Support Pipe statements [#6870](https://github.com/sqlfluff/sqlfluff/pull/6870) [@WittierDinosaur](https://github.com/WittierDinosaur)
* LT01: Brackets should touch datatypes [#6867](https://github.com/sqlfluff/sqlfluff/pull/6867) [@keraion](https://github.com/keraion)
* chore: Clean up OptionallyDelimited workarounds in Snowflake [#6866](https://github.com/sqlfluff/sqlfluff/pull/6866) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Add pgvector operators [#6863](https://github.com/sqlfluff/sqlfluff/pull/6863) [@reteps](https://github.com/reteps)
* Add support for OFFSET to ANSI and POSTGRES dialect [#6862](https://github.com/sqlfluff/sqlfluff/pull/6862) [@reteps](https://github.com/reteps)
* Terminate SELECT with ON CONFLICT [#6864](https://github.com/sqlfluff/sqlfluff/pull/6864) [@reteps](https://github.com/reteps)
* feat(snowflake): add support for 'DROP ICEBERG TABLE' statement [#6860](https://github.com/sqlfluff/sqlfluff/pull/6860) [@VishalSinha1103](https://github.com/VishalSinha1103)
* SQLite: allow trailing unsigned [#6856](https://github.com/sqlfluff/sqlfluff/pull/6856) [@covracer](https://github.com/covracer)
* Fixes Oracle parsing tree with `/` operator. [#6853](https://github.com/sqlfluff/sqlfluff/pull/6853) [@joaostorrer](https://github.com/joaostorrer)
* OptionallyDelimited Grammar [#6837](https://github.com/sqlfluff/sqlfluff/pull/6837) [@WittierDinosaur](https://github.com/WittierDinosaur)
* TSQL: Add support for JSON_ARRAY and JSON_OBJECT [#6845](https://github.com/sqlfluff/sqlfluff/pull/6845) [@nathanthorell](https://github.com/nathanthorell)
* Optimise CI test performance [#6829](https://github.com/sqlfluff/sqlfluff/pull/6829) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Snowflake: add EXTERNAL VOLUME and EXECUTE MANAGED TASK parameters to GRANT clause [#6839](https://github.com/sqlfluff/sqlfluff/pull/6839) [@moreaupascal56](https://github.com/moreaupascal56)
* Adds support for `REMOVE DUPLICATES` clause in merge statements in Redshift [#6841](https://github.com/sqlfluff/sqlfluff/pull/6841) [@joaostorrer](https://github.com/joaostorrer)
* Redshift: Add support for `select exclude` syntax [#6838](https://github.com/sqlfluff/sqlfluff/pull/6838) [@pierrand](https://github.com/pierrand)
* Snowflake: Create Network Policy Network Rule List [#6835](https://github.com/sqlfluff/sqlfluff/pull/6835) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Snowflake: Full support of resource monitors [#6834](https://github.com/sqlfluff/sqlfluff/pull/6834) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Remove AliasedObjectReferenceSegment [#6833](https://github.com/sqlfluff/sqlfluff/pull/6833) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: Fix RETURNING Select terminator [#6832](https://github.com/sqlfluff/sqlfluff/pull/6832) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Trino: Better support for CreateTable [#6831](https://github.com/sqlfluff/sqlfluff/pull/6831) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Snowflake: Support use_privatelink_endpoint [#6830](https://github.com/sqlfluff/sqlfluff/pull/6830) [@WittierDinosaur](https://github.com/WittierDinosaur)
* CV12 rule to exclude APPLY clause from the rule [#6828](https://github.com/sqlfluff/sqlfluff/pull/6828) [@paysni](https://github.com/paysni)
* Set up Docker development environment [#6826](https://github.com/sqlfluff/sqlfluff/pull/6826) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Feat: Snowflake, Add catalog integration & create iceberg table [#6793](https://github.com/sqlfluff/sqlfluff/pull/6793) [@moreaupascal56](https://github.com/moreaupascal56)
* Snowflake: Add create API INTEGRATION support [#6815](https://github.com/sqlfluff/sqlfluff/pull/6815) [@moreaupascal56](https://github.com/moreaupascal56)


## New Contributors
* [@pierrand](https://github.com/pierrand) made their first contribution in [#6838](https://github.com/sqlfluff/sqlfluff/pull/6838)
* [@covracer](https://github.com/covracer) made their first contribution in [#6856](https://github.com/sqlfluff/sqlfluff/pull/6856)
* [@VishalSinha1103](https://github.com/VishalSinha1103) made their first contribution in [#6860](https://github.com/sqlfluff/sqlfluff/pull/6860)
* [@reteps](https://github.com/reteps) made their first contribution in [#6864](https://github.com/sqlfluff/sqlfluff/pull/6864)
* [@mxr](https://github.com/mxr) made their first contribution in [#6879](https://github.com/sqlfluff/sqlfluff/pull/6879)
* [@thomascjohnson](https://github.com/thomascjohnson) made their first contribution in [#6895](https://github.com/sqlfluff/sqlfluff/pull/6895)
* [@wyardley](https://github.com/wyardley) made their first contribution in [#6892](https://github.com/sqlfluff/sqlfluff/pull/6892)
* [@joaonunesk](https://github.com/joaonunesk) made their first contribution in [#6901](https://github.com/sqlfluff/sqlfluff/pull/6901)
* [@dreik](https://github.com/dreik) made their first contribution in [#6852](https://github.com/sqlfluff/sqlfluff/pull/6852)
* [@cpwithers](https://github.com/cpwithers) made their first contribution in [#6910](https://github.com/sqlfluff/sqlfluff/pull/6910)
* [@studansp](https://github.com/studansp) made their first contribution in [#6936](https://github.com/sqlfluff/sqlfluff/pull/6936)
* [@ykicisk](https://github.com/ykicisk) made their first contribution in [#6928](https://github.com/sqlfluff/sqlfluff/pull/6928)
* [@ShaneMazur](https://github.com/ShaneMazur) made their first contribution in [#6875](https://github.com/sqlfluff/sqlfluff/pull/6875)
* [@M-van-alten-BW](https://github.com/M-van-alten-BW) made their first contribution in [#6848](https://github.com/sqlfluff/sqlfluff/pull/6848)

## [3.4.0] - 2025-04-17

## Highlights

This release brings a couple of breaking changes:
* We have dropped support for Python 3.8
* We have a new rule: `LT15` (`layout.newlines`). This rule allows you to control the number of consecutive
  blank lines both inside, and outside of queries.

We also have a host of dialect improvements, bugfixes, and general code clean-up. This release has *79* contributions in it!

Also, welcome to the **thirteen** new contributors! Thanks for your contributions!

## What’s Changed

* Clickhouse: support more complex types and functions in table definition [#6804](https://github.com/sqlfluff/sqlfluff/pull/6804) [@LSturtew](https://github.com/LSturtew)
* feat: Add possibility to set dbt project_dir as environment variable [#6737](https://github.com/sqlfluff/sqlfluff/pull/6737) [@svdimchenko](https://github.com/svdimchenko)
* Add support for `ZEROFILL` columns in MySQL. [#6735](https://github.com/sqlfluff/sqlfluff/pull/6735) [@joaostorrer](https://github.com/joaostorrer)
* RF02: Add config for ignoring external references found in subqueries [#6791](https://github.com/sqlfluff/sqlfluff/pull/6791) [@keraion](https://github.com/keraion)
* Fix `CREATE TABLE` statements in Redshift. [#6808](https://github.com/sqlfluff/sqlfluff/pull/6808) [@joaostorrer](https://github.com/joaostorrer)
* Improve support for `CREATE USER` statements in Oracle. [#6809](https://github.com/sqlfluff/sqlfluff/pull/6809) [@joaostorrer](https://github.com/joaostorrer)
* Add support for the WITH clause for an OPENROWSET in T-SQL [#6810](https://github.com/sqlfluff/sqlfluff/pull/6810) [@rayz90](https://github.com/rayz90)
* Add hybrid tables to Snowflake dialect [#6812](https://github.com/sqlfluff/sqlfluff/pull/6812) [@moreaupascal56](https://github.com/moreaupascal56)
* Trino Dialect - Parse UNNEST (...) WITH ORDINALITY [#6813](https://github.com/sqlfluff/sqlfluff/pull/6813) [@rileymcdowell](https://github.com/rileymcdowell)
* Adds support for `varchar(max)` in Redshift. [#6806](https://github.com/sqlfluff/sqlfluff/pull/6806) [@joaostorrer](https://github.com/joaostorrer)
* BigQuery: Make select replace `AS` not optional [#6780](https://github.com/sqlfluff/sqlfluff/pull/6780) [@keraion](https://github.com/keraion)
* CI: Update add-to-release-notes to use ubuntu-latest [#6798](https://github.com/sqlfluff/sqlfluff/pull/6798) [@keraion](https://github.com/keraion)
* CI: mirror image deployment to ghcr.io [#6790](https://github.com/sqlfluff/sqlfluff/pull/6790) [@keraion](https://github.com/keraion)
* add ERROR_INTEGRATION to AlterPipeSegment [#6796](https://github.com/sqlfluff/sqlfluff/pull/6796) [@moreaupascal56](https://github.com/moreaupascal56)
* Housekeeping: snowflake use CommentEqualsClauseSegment everywhere [#6795](https://github.com/sqlfluff/sqlfluff/pull/6795) [@moreaupascal56](https://github.com/moreaupascal56)
* Allow quoted charset identifiers for MySQL/MariaDB [#6781](https://github.com/sqlfluff/sqlfluff/pull/6781) [@pprkut](https://github.com/pprkut)
* Fix reserved keywords in Postgres. [#6782](https://github.com/sqlfluff/sqlfluff/pull/6782) [@joaostorrer](https://github.com/joaostorrer)
* Adds support for user defined datatypes in Redshift. [#6783](https://github.com/sqlfluff/sqlfluff/pull/6783) [@joaostorrer](https://github.com/joaostorrer)
* improve alter table statement handling for clickhouse dialect [#6787](https://github.com/sqlfluff/sqlfluff/pull/6787) [@LSturtew](https://github.com/LSturtew)
* Athena: Support some Trino-based v3 functions [#6788](https://github.com/sqlfluff/sqlfluff/pull/6788) [@keraion](https://github.com/keraion)
* SparkSQL/Databricks: Support dot sign operator [#6789](https://github.com/sqlfluff/sqlfluff/pull/6789) [@keraion](https://github.com/keraion)
* RF02: do not trigger on snowflake lambda anonymous parameters [#6689](https://github.com/sqlfluff/sqlfluff/pull/6689) [@shervinmathieu](https://github.com/shervinmathieu)
* Adding additional object to grant statement in snowflake dialect [#6779](https://github.com/sqlfluff/sqlfluff/pull/6779) [@SteveFrensch](https://github.com/SteveFrensch)
* Adds support for `+=`, `-=`, `*=`, `/=` and `%=` operators in tsql. [#6756](https://github.com/sqlfluff/sqlfluff/pull/6756) [@joaostorrer](https://github.com/joaostorrer)
* ST11: Fix quoted table name comparisons [#6768](https://github.com/sqlfluff/sqlfluff/pull/6768) [@keraion](https://github.com/keraion)
* Formatter Stub Types [#6761](https://github.com/sqlfluff/sqlfluff/pull/6761) [@alanmcruickshank](https://github.com/alanmcruickshank)
* CP02, LT01: Fix duplicated elements generated from a `FixPatch` ordering conflict [#6769](https://github.com/sqlfluff/sqlfluff/pull/6769) [@keraion](https://github.com/keraion)
* Added support for geospatial data for MySQL [#6765](https://github.com/sqlfluff/sqlfluff/pull/6765) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* Adds support for identity clause in `CREATE TABLE` and `ALTER TABLE` statements in Oracle. [#6767](https://github.com/sqlfluff/sqlfluff/pull/6767) [@joaostorrer](https://github.com/joaostorrer)
* Fix `PivotSegment` to accept alias in `FunctionSegment` in Oracle. [#6766](https://github.com/sqlfluff/sqlfluff/pull/6766) [@joaostorrer](https://github.com/joaostorrer)
* New Rule: LT15 [#6641](https://github.com/sqlfluff/sqlfluff/pull/6641) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Additional cleanup for python 3.9 [#6758](https://github.com/sqlfluff/sqlfluff/pull/6758) [@keraion](https://github.com/keraion)
* feat(snowflake): allow reference variables in create task  [#6759](https://github.com/sqlfluff/sqlfluff/pull/6759) [@mrlannigan](https://github.com/mrlannigan)
* Always use utf-8 encoding for toml files [#6760](https://github.com/sqlfluff/sqlfluff/pull/6760) [@keraion](https://github.com/keraion)
* Fix rule failures for MySQL/MariaDB with backticked identifiers [#6702](https://github.com/sqlfluff/sqlfluff/pull/6702) [@pprkut](https://github.com/pprkut)
* `ON CONFLICT` indentation for Postgres [#6660](https://github.com/sqlfluff/sqlfluff/pull/6660) [@WillMatthews](https://github.com/WillMatthews)
* Update release instructions [#6751](https://github.com/sqlfluff/sqlfluff/pull/6751) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add support for Oracle PL/SQL (Procedures, Functions, Packages, Triggers, Types, Cursors, Loops) [#6635](https://github.com/sqlfluff/sqlfluff/pull/6635) [@joaostorrer](https://github.com/joaostorrer)
* Tighter typing of Rule configs [#6750](https://github.com/sqlfluff/sqlfluff/pull/6750) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix: column aliases should find the topmost alias [#6755](https://github.com/sqlfluff/sqlfluff/pull/6755) [@keraion](https://github.com/keraion)
* AM08: Handle any-cased `UNNEST` [#6757](https://github.com/sqlfluff/sqlfluff/pull/6757) [@keraion](https://github.com/keraion)
* Python 3.9+ Type simplifications [#6745](https://github.com/sqlfluff/sqlfluff/pull/6745) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake dynamic table fixes [#6748](https://github.com/sqlfluff/sqlfluff/pull/6748) [@ulixius9](https://github.com/ulixius9)
* Update TSQL Execute Statement for Expressions [#6744](https://github.com/sqlfluff/sqlfluff/pull/6744) [@nathanthorell](https://github.com/nathanthorell)
* Duckdb: Adding InsertStatementSegment for Duckdb specifics [#6740](https://github.com/sqlfluff/sqlfluff/pull/6740) [@nathanthorell](https://github.com/nathanthorell)
* Drop support for Python 3.8 [#6743](https://github.com/sqlfluff/sqlfluff/pull/6743) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Fix tox config so that it supports spaces in the path name (#6726) [#6727](https://github.com/sqlfluff/sqlfluff/pull/6727) [@maxgrenderjones](https://github.com/maxgrenderjones)
* BigQuery: support UNION ALL BY NAME and other new set operator modifiers [#6722](https://github.com/sqlfluff/sqlfluff/pull/6722) [@Robin-C](https://github.com/Robin-C)
* Fill in gap in parsing `create user rsa_public_key=...` / snowflake [#6731](https://github.com/sqlfluff/sqlfluff/pull/6731) [@juli4nb4dillo](https://github.com/juli4nb4dillo)
* Adds support for partition options in `ALTER TABLE` statements in MySQL. [#6742](https://github.com/sqlfluff/sqlfluff/pull/6742) [@joaostorrer](https://github.com/joaostorrer)
* Update oracle reserved keywords. [#6730](https://github.com/sqlfluff/sqlfluff/pull/6730) [@joaostorrer](https://github.com/joaostorrer)
* Add support in TSQL for Open Symmetric Key [#6736](https://github.com/sqlfluff/sqlfluff/pull/6736) [@nathanthorell](https://github.com/nathanthorell)
* Cleaning: Remove Todo set tag from Snowflake ALTER TABLE statement [#6738](https://github.com/sqlfluff/sqlfluff/pull/6738) [@moreaupascal56](https://github.com/moreaupascal56)
* SparkSQL: Make colon optional in `STRUCT` datatype [#6739](https://github.com/sqlfluff/sqlfluff/pull/6739) [@NormallyGaussian](https://github.com/NormallyGaussian)
* Redshift: Support GROUP BY ALL [#6714](https://github.com/sqlfluff/sqlfluff/pull/6714) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Fix tests with Click 8.2 [#6706](https://github.com/sqlfluff/sqlfluff/pull/6706) [@cjwatson](https://github.com/cjwatson)
* Remove `USER` from reserved words in Postgres. [#6707](https://github.com/sqlfluff/sqlfluff/pull/6707) [@joaostorrer](https://github.com/joaostorrer)
* Add support for `key: value` syntax in functions in Postgres. [#6708](https://github.com/sqlfluff/sqlfluff/pull/6708) [@joaostorrer](https://github.com/joaostorrer)
* Fill in Gap in Snowflake `DROP DYNAMIC TABLE` [#6673](https://github.com/sqlfluff/sqlfluff/pull/6673) [@LoganPrice344](https://github.com/LoganPrice344)
* Fill in Gap in Snowflake `ALTER TABLE` Parsing [#6654](https://github.com/sqlfluff/sqlfluff/pull/6654) [@LoganPrice344](https://github.com/LoganPrice344)
* Fill in Gap in Snowflake `CREATE AUTHENTICATION POLICY` Parsing [#6685](https://github.com/sqlfluff/sqlfluff/pull/6685) [@LoganPrice344](https://github.com/LoganPrice344)
* Adds support for `JoinClauseSegment` in `DeleteStatementSegment` in Postgres [#6692](https://github.com/sqlfluff/sqlfluff/pull/6692) [@joaostorrer](https://github.com/joaostorrer)
* Fix check constraints in `ALTER TABLE` statements in Oracle. [#6661](https://github.com/sqlfluff/sqlfluff/pull/6661) [@joaostorrer](https://github.com/joaostorrer)
* Add support for Obevo annotations. [#6662](https://github.com/sqlfluff/sqlfluff/pull/6662) [@joaostorrer](https://github.com/joaostorrer)
* Add support for `DEFAULT` keyword as function parameter in tsql. [#6663](https://github.com/sqlfluff/sqlfluff/pull/6663) [@joaostorrer](https://github.com/joaostorrer)
* Fill in gap in `DECLARE` Syntax [#6665](https://github.com/sqlfluff/sqlfluff/pull/6665) [@LoganPrice344](https://github.com/LoganPrice344)
* AL03: Lint for missing aliases on subqueries [#6666](https://github.com/sqlfluff/sqlfluff/pull/6666) [@keraion](https://github.com/keraion)
* IN TABLE/CTE and implicit Array, Tuple support for ClickHouse [#6667](https://github.com/sqlfluff/sqlfluff/pull/6667) [@pheepa](https://github.com/pheepa)
* ST11: Fix rule name in documentation for `noqa` [#6668](https://github.com/sqlfluff/sqlfluff/pull/6668) [@keraion](https://github.com/keraion)
* Fill in Gap in Snowflake `ALTER TABLE` Parsing [#6671](https://github.com/sqlfluff/sqlfluff/pull/6671) [@LoganPrice344](https://github.com/LoganPrice344)
* Allows Snowflake `CREATE ROW ACCESS POLICY` to Parse Quoted Policy Names [#6648](https://github.com/sqlfluff/sqlfluff/pull/6648) [@LoganPrice344](https://github.com/LoganPrice344)
* Add support for `EVENT` statements in MySQL. [#6646](https://github.com/sqlfluff/sqlfluff/pull/6646) [@joaostorrer](https://github.com/joaostorrer)
* Fill in Gap in Snowflake `Exception` Parsing [#6645](https://github.com/sqlfluff/sqlfluff/pull/6645) [@LoganPrice344](https://github.com/LoganPrice344)
* Snowflake: Add TITLE parameter support in CREATE STREAMLIT statement [#6642](https://github.com/sqlfluff/sqlfluff/pull/6642) [@kawashiro](https://github.com/kawashiro)
* TSQL: Add support for OPENQUERY [#6640](https://github.com/sqlfluff/sqlfluff/pull/6640) [@nathanthorell](https://github.com/nathanthorell)
* Snowflake: Add support for CORTEX SEARCH SERVICE [#6639](https://github.com/sqlfluff/sqlfluff/pull/6639) [@sfc-gh-amauser](https://github.com/sfc-gh-amauser)
* Add support for `WithCompoundStatementSegment` in procedures in Postgres [#6632](https://github.com/sqlfluff/sqlfluff/pull/6632) [@joaostorrer](https://github.com/joaostorrer)
* Add support for `SET NEW.<column>` statements in MySQL. [#6634](https://github.com/sqlfluff/sqlfluff/pull/6634) [@joaostorrer](https://github.com/joaostorrer)
* feat: Add missing parquet file format keywords to SF dialect [#6638](https://github.com/sqlfluff/sqlfluff/pull/6638) [@jjlkant](https://github.com/jjlkant)


## New Contributors
* [@jjlkant](https://github.com/jjlkant) made their first contribution in [#6638](https://github.com/sqlfluff/sqlfluff/pull/6638)
* [@sfc-gh-amauser](https://github.com/sfc-gh-amauser) made their first contribution in [#6639](https://github.com/sqlfluff/sqlfluff/pull/6639)
* [@cjwatson](https://github.com/cjwatson) made their first contribution in [#6706](https://github.com/sqlfluff/sqlfluff/pull/6706)
* [@NormallyGaussian](https://github.com/NormallyGaussian) made their first contribution in [#6739](https://github.com/sqlfluff/sqlfluff/pull/6739)
* [@juli4nb4dillo](https://github.com/juli4nb4dillo) made their first contribution in [#6731](https://github.com/sqlfluff/sqlfluff/pull/6731)
* [@Robin-C](https://github.com/Robin-C) made their first contribution in [#6722](https://github.com/sqlfluff/sqlfluff/pull/6722)
* [@maxgrenderjones](https://github.com/maxgrenderjones) made their first contribution in [#6727](https://github.com/sqlfluff/sqlfluff/pull/6727)
* [@WillMatthews](https://github.com/WillMatthews) made their first contribution in [#6660](https://github.com/sqlfluff/sqlfluff/pull/6660)
* [@mrlannigan](https://github.com/mrlannigan) made their first contribution in [#6759](https://github.com/sqlfluff/sqlfluff/pull/6759)
* [@SteveFrensch](https://github.com/SteveFrensch) made their first contribution in [#6779](https://github.com/sqlfluff/sqlfluff/pull/6779)
* [@shervinmathieu](https://github.com/shervinmathieu) made their first contribution in [#6689](https://github.com/sqlfluff/sqlfluff/pull/6689)
* [@LSturtew](https://github.com/LSturtew) made their first contribution in [#6787](https://github.com/sqlfluff/sqlfluff/pull/6787)
* [@svdimchenko](https://github.com/svdimchenko) made their first contribution in [#6737](https://github.com/sqlfluff/sqlfluff/pull/6737)

## [3.3.1] - 2025-02-05

## Highlights

This is a bugfix release resolving a several issues from 3.3.0 and previously.

* Dialect improvements for Snowflake, Oracle, SQLite, BigQuery, TSQL, Databricks,
  SparkSQL, Hive, Trino & Postgres.
* Rule improvements for AL04, AM08, RF01, RF02, ST03, ST05, ST09, ST10, ST11.

This release also includes the first contributions from **thirteen** new contributors!
Welcome to the project and thank you for your contributions. 🎉🎉🏆🏆🎉🎉

## What’s Changed

* Update acronym ETL/ELT in README.md [#6500](https://github.com/sqlfluff/sqlfluff/pull/6500) [@galenseilis](https://github.com/galenseilis)
* Fill in Gap for Snowflake `CREATE` Syntax Parsing [#6514](https://github.com/sqlfluff/sqlfluff/pull/6514) [@LoganPrice344](https://github.com/LoganPrice344)
* Add support for PostGIS `geometry(point)` datatype. [#6543](https://github.com/sqlfluff/sqlfluff/pull/6543) [@joaostorrer](https://github.com/joaostorrer)
* Allow double equals in hive dialect [#6623](https://github.com/sqlfluff/sqlfluff/pull/6623) [@TheCleric](https://github.com/TheCleric)
* Bump Python version in the docs and metadata [#6626](https://github.com/sqlfluff/sqlfluff/pull/6626) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Added support for Variable Substitution for `Snowflake` `Target_lag` [#6567](https://github.com/sqlfluff/sqlfluff/pull/6567) [@LoganPrice344](https://github.com/LoganPrice344)
* Sqlite: Added `set_clause_list` to `UPDATE` statement [#6605](https://github.com/sqlfluff/sqlfluff/pull/6605) [@keraion](https://github.com/keraion)
* Oracle: Support for `NOMAXVALUE` and `NOMINVALUE` [#6606](https://github.com/sqlfluff/sqlfluff/pull/6606) [@keraion](https://github.com/keraion)
* RF02: Handle additional edge cases with subqueries [#6607](https://github.com/sqlfluff/sqlfluff/pull/6607) [@keraion](https://github.com/keraion)
* TSQL Add Set Context_Info and Replicate function [#6613](https://github.com/sqlfluff/sqlfluff/pull/6613) [@nathanthorell](https://github.com/nathanthorell)
* Add Support for Snowflake Variables  [#6618](https://github.com/sqlfluff/sqlfluff/pull/6618) [@LoganPrice344](https://github.com/LoganPrice344)
* Add support for BigQuery `LOAD DATA` statement [#6612](https://github.com/sqlfluff/sqlfluff/pull/6612) [@VMois](https://github.com/VMois)
* CI: Update to black 25.1 and pre-commit hooks [#6615](https://github.com/sqlfluff/sqlfluff/pull/6615) [@keraion](https://github.com/keraion)
* Add support for psql `\gset` and `\gexec` meta commands. [#6555](https://github.com/sqlfluff/sqlfluff/pull/6555) [@joaostorrer](https://github.com/joaostorrer)
* TSQL improve support for CREATE USER [#6608](https://github.com/sqlfluff/sqlfluff/pull/6608) [@nathanthorell](https://github.com/nathanthorell)
* Add support for Postgres `ALTER FOREIGN TABLE` statement. [#6597](https://github.com/sqlfluff/sqlfluff/pull/6597) [@joaostorrer](https://github.com/joaostorrer)
* Add zip and zip_strict dbt jinja2 functions [#6564](https://github.com/sqlfluff/sqlfluff/pull/6564) [@boushphong](https://github.com/boushphong)
* TSQL: fix for hex default constraint [#6586](https://github.com/sqlfluff/sqlfluff/pull/6586) [@nathanthorell](https://github.com/nathanthorell)
* Add support for Oracle SQL*Plus substitution variable `&`. [#6573](https://github.com/sqlfluff/sqlfluff/pull/6573) [@joaostorrer](https://github.com/joaostorrer)
* ST11: Table and wildcard reference fixes [#6572](https://github.com/sqlfluff/sqlfluff/pull/6572) [@keraion](https://github.com/keraion)
* Adding support in TSQL for Create Login [#6570](https://github.com/sqlfluff/sqlfluff/pull/6570) [@nathanthorell](https://github.com/nathanthorell)
* ST05: Ordering and rule conflict fixes [#6578](https://github.com/sqlfluff/sqlfluff/pull/6578) [@keraion](https://github.com/keraion)
* TSQL: Add `WITH ROLLUP` option for `GROUP BY` [#6579](https://github.com/sqlfluff/sqlfluff/pull/6579) [@keraion](https://github.com/keraion)
* ST03: Handle quotes in CTE names [#6591](https://github.com/sqlfluff/sqlfluff/pull/6591) [@keraion](https://github.com/keraion)
* ST09: Handle `lt_eq_gt` operator [#6592](https://github.com/sqlfluff/sqlfluff/pull/6592) [@keraion](https://github.com/keraion)
* AL04: Check for duplicates in subquery aliases and table references [#6593](https://github.com/sqlfluff/sqlfluff/pull/6593) [@keraion](https://github.com/keraion)
* TSQL: adds drop and add period to alter table [#6590](https://github.com/sqlfluff/sqlfluff/pull/6590) [@nathanthorell](https://github.com/nathanthorell)
* [Starrocks] Support for generated columns [#6581](https://github.com/sqlfluff/sqlfluff/pull/6581) [@maver1ck](https://github.com/maver1ck)
* Fix TSQL OPENROWSET for ADLS use (#5114) [#6584](https://github.com/sqlfluff/sqlfluff/pull/6584) [@rayz90](https://github.com/rayz90)
* Add support for Postgres `CREATE OPERATOR` syntax. [#6540](https://github.com/sqlfluff/sqlfluff/pull/6540) [@joaostorrer](https://github.com/joaostorrer)
* Update postgres bare functions. [#6545](https://github.com/sqlfluff/sqlfluff/pull/6545) [@joaostorrer](https://github.com/joaostorrer)
* Add Postgres `DROP FOREIGN TABLE` statement. [#6548](https://github.com/sqlfluff/sqlfluff/pull/6548) [@joaostorrer](https://github.com/joaostorrer)
* Add support for Postgres full text search operator `!!`. [#6541](https://github.com/sqlfluff/sqlfluff/pull/6541) [@joaostorrer](https://github.com/joaostorrer)
* Fix Snowflake Dynamic Table Parsing [#6566](https://github.com/sqlfluff/sqlfluff/pull/6566) [@ulixius9](https://github.com/ulixius9)
* add variable use in tsql TemporalQuerySegment [#6565](https://github.com/sqlfluff/sqlfluff/pull/6565) [@nathanthorell](https://github.com/nathanthorell)
* Add support for Postgres functions with column referenced type and argmode between parameter name and datatype. [#6542](https://github.com/sqlfluff/sqlfluff/pull/6542) [@joaostorrer](https://github.com/joaostorrer)
* add MariaDB to README.md [#6559](https://github.com/sqlfluff/sqlfluff/pull/6559) [@robertsilen](https://github.com/robertsilen)
* mypyc: workaround for ABC inheritance [#6552](https://github.com/sqlfluff/sqlfluff/pull/6552) [@keraion](https://github.com/keraion)
* Add DuckDB to RF01 filter for dialects with dot-access [#6554](https://github.com/sqlfluff/sqlfluff/pull/6554) [@brunobeltran](https://github.com/brunobeltran)
* Fill in Gap in Snowflake `ALTER TAG` Syntax [#6531](https://github.com/sqlfluff/sqlfluff/pull/6531) [@LoganPrice344](https://github.com/LoganPrice344)
* Fill in Gap in `CREATE ROW ACCESS POLICY` Syntax Parsing [#6550](https://github.com/sqlfluff/sqlfluff/pull/6550) [@LoganPrice344](https://github.com/LoganPrice344)
* [docs] Update CONTRIBUTING.md virtual env setup instructions [#6538](https://github.com/sqlfluff/sqlfluff/pull/6538) [@sarahmccuan](https://github.com/sarahmccuan)
* Added logic to parse named row fields using reference operator (.) for trino dialect [#6536](https://github.com/sqlfluff/sqlfluff/pull/6536) [@prabh-me](https://github.com/prabh-me)
* SparkSQL dialect: Allow datatypes for column definition in create view statements [#6518](https://github.com/sqlfluff/sqlfluff/pull/6518) [@KikeSenpai](https://github.com/KikeSenpai)
* Fill in Gap for `ALTER_TABLE_COLUMN` Syntax Parsing [#6526](https://github.com/sqlfluff/sqlfluff/pull/6526) [@LoganPrice344](https://github.com/LoganPrice344)
* fix: databricks describe volume recognition [#6529](https://github.com/sqlfluff/sqlfluff/pull/6529) [@benfdking](https://github.com/benfdking)
* Fill in Gap in Snowflake `ALTER ROW ACCESS POLICY` Syntax Parsing [#6534](https://github.com/sqlfluff/sqlfluff/pull/6534) [@LoganPrice344](https://github.com/LoganPrice344)
* Fill in Gap for Snowflake `ALTER warehouse` Syntax [#6516](https://github.com/sqlfluff/sqlfluff/pull/6516) [@LoganPrice344](https://github.com/LoganPrice344)
* [docs] Update missing convention whitespace for CV10 [#6528](https://github.com/sqlfluff/sqlfluff/pull/6528) [@sarahmccuan](https://github.com/sarahmccuan)
* Fill in gaps for `GRANT` syntax [#6520](https://github.com/sqlfluff/sqlfluff/pull/6520) [@LoganPrice344](https://github.com/LoganPrice344)
* Snowflake: allow multiple predecessor tasks in CREATE/ALTER TASK [#6510](https://github.com/sqlfluff/sqlfluff/pull/6510) [@mrebaker](https://github.com/mrebaker)
* AM08: fix edge cases [#6506](https://github.com/sqlfluff/sqlfluff/pull/6506) [@rogalski](https://github.com/rogalski)
* ST10: Fix edge cases [#6505](https://github.com/sqlfluff/sqlfluff/pull/6505) [@rogalski](https://github.com/rogalski)
* Snowflake - Fill in gaps in `GRANT` command parsing [#6503](https://github.com/sqlfluff/sqlfluff/pull/6503) [@korverdev](https://github.com/korverdev)
* Add support for Snowflake's `CREATE OR ALTER` syntax [#6497](https://github.com/sqlfluff/sqlfluff/pull/6497) [@korverdev](https://github.com/korverdev)
* TSQL dialect - Allow for multiple columns in ALTER TABLE DROP COLUMN statements [#6501](https://github.com/sqlfluff/sqlfluff/pull/6501) [@korverdev](https://github.com/korverdev)


## New Contributors
* [@korverdev](https://github.com/korverdev) made their first contribution in [#6501](https://github.com/sqlfluff/sqlfluff/pull/6501)
* [@LoganPrice344](https://github.com/LoganPrice344) made their first contribution in [#6520](https://github.com/sqlfluff/sqlfluff/pull/6520)
* [@sarahmccuan](https://github.com/sarahmccuan) made their first contribution in [#6528](https://github.com/sqlfluff/sqlfluff/pull/6528)
* [@benfdking](https://github.com/benfdking) made their first contribution in [#6529](https://github.com/sqlfluff/sqlfluff/pull/6529)
* [@KikeSenpai](https://github.com/KikeSenpai) made their first contribution in [#6518](https://github.com/sqlfluff/sqlfluff/pull/6518)
* [@prabh-me](https://github.com/prabh-me) made their first contribution in [#6536](https://github.com/sqlfluff/sqlfluff/pull/6536)
* [@brunobeltran](https://github.com/brunobeltran) made their first contribution in [#6554](https://github.com/sqlfluff/sqlfluff/pull/6554)
* [@robertsilen](https://github.com/robertsilen) made their first contribution in [#6559](https://github.com/sqlfluff/sqlfluff/pull/6559)
* [@nathanthorell](https://github.com/nathanthorell) made their first contribution in [#6565](https://github.com/sqlfluff/sqlfluff/pull/6565)
* [@rayz90](https://github.com/rayz90) made their first contribution in [#6584](https://github.com/sqlfluff/sqlfluff/pull/6584)
* [@boushphong](https://github.com/boushphong) made their first contribution in [#6564](https://github.com/sqlfluff/sqlfluff/pull/6564)
* [@VMois](https://github.com/VMois) made their first contribution in [#6612](https://github.com/sqlfluff/sqlfluff/pull/6612)
* [@galenseilis](https://github.com/galenseilis) made their first contribution in [#6500](https://github.com/sqlfluff/sqlfluff/pull/6500)

## [3.3.0] - 2024-12-10

## Highlights

This release brings a few more significant changes. Especially given the introduction
of several new rules, we highly recommend testing this release on your project before
upgrading to make sure they are configured appropriately for your project style guide.
As always, we have tried to make sure that the defaults for all new rules are both
widely applicable, and fairly light touch. While all have been tested on some existing
larger codebases which the maintainers have access to - do still report any bugs you
might find on GitHub in the usual manner.

* We've dropped the `appdirs` package as a dependency (as an abandoned project)
  and instead added `platformdirs` instead. Users should not notice any functionality
  changes beyond the different dependency.
* *TWO* new dialects: _Impala_ and _StarRocks_.
* *FIVE* new rules:
  * `AM08` (`ambiguous.join_condition`), which detects `JOIN` clauses without
    conditions (i.e. without an `ON` or `USING` clause). These are often typos
    and can result in significant row count increases if unintended.
  * `CV12` (`convention.join_condition`), which is related to `AM08` and detects
    cases where users have used a `WHERE` clause instead of a `JOIN ... ON ...`
    clause to do their join conditions. The join condition is a form of metadata
    and should communicate to the end user how the table should be joined. By
    mixing this information into the `WHERE` clause it makes the SQL harder to
    understand.
  * `LT14` (`layout.keyword_newline`), which allows certain keywords to trigger
    line breaks in queries. Primarily this forces the main `SELECT` statement
    clauses like `WHERE`, `GROUP BY` etc. onto new lines. This rule has been
    designed to be highly configurable, but with sensible light-touch defaults.
    Check out the docs to adapt it to the conventions of your project.
  * `ST10` (`structure.constant_expression`), some SQL users include redundant
    expressions in their code (e.g. `WHERE tbl.col = tbl.col`). These conditions
    always evaluate to a constant outcome (i.e. always evaluate as `TRUE` or
    `FALSE`) as so add no functionality or meaning to the query. This rule catches
    them.
  * `ST11` (`structure.unused_join`), which detects unused joins in SQL statements,
    and is designed to catch tables that were once used, but where the column
    references have since been removed and now the table is unnecessary.

Beyond these changes, we've seen a whole host of dialect improvements to almost
*all* of the supported dialects and several bugfixes which are combined into this
release.

We also welcome **TWELVE** new contributors to the project in this release. Thanks
to all of them for their hard work 🚀🏆🚀.

## What’s Changed

* New Rule LT14: Keyword line positioning [#6213](https://github.com/sqlfluff/sqlfluff/pull/6213) [@keraion](https://github.com/keraion)
* New Rule ST11: Detect unused tables in join [#5266](https://github.com/sqlfluff/sqlfluff/pull/5266) [@danparizher](https://github.com/danparizher)
* Snowflake Create Table allow inline foreign key with on delete … [#6486](https://github.com/sqlfluff/sqlfluff/pull/6486) [@WobblyRobbly](https://github.com/WobblyRobbly)
* Fix minor linting error in CI [#6483](https://github.com/sqlfluff/sqlfluff/pull/6483) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake: alter table on delete and update support [#6473](https://github.com/sqlfluff/sqlfluff/pull/6473) [@WobblyRobbly](https://github.com/WobblyRobbly)
* New Rules AM08 + CV12: Detect implicit cross joins [#6239](https://github.com/sqlfluff/sqlfluff/pull/6239) [@rogalski](https://github.com/rogalski)
* New Rule ST10: const expression checker [#6392](https://github.com/sqlfluff/sqlfluff/pull/6392) [@rogalski](https://github.com/rogalski)
* DuckDB: Support MAP data type [#6478](https://github.com/sqlfluff/sqlfluff/pull/6478) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Hive: Add 'ALTER VIEW' query grammar [#6479](https://github.com/sqlfluff/sqlfluff/pull/6479) [@mrebaker](https://github.com/mrebaker)
* Standardise json operator spacing between dialects [#6447](https://github.com/sqlfluff/sqlfluff/pull/6447) [@WittierDinosaur](https://github.com/WittierDinosaur)
* fixes #6463: Set Variable Parsing for SparkSQL and Databricks [#6464](https://github.com/sqlfluff/sqlfluff/pull/6464) [@fstg1992](https://github.com/fstg1992)
* Teradata: support REPLACE VIEW and LOCKING ... FOR ... syntax [#6467](https://github.com/sqlfluff/sqlfluff/pull/6467) [@V-D-L-P](https://github.com/V-D-L-P)
* Rule names in warnings logic [#6459](https://github.com/sqlfluff/sqlfluff/pull/6459) [@LuigiCerone](https://github.com/LuigiCerone)
* Bigquery: Support column level key definitions [#6465](https://github.com/sqlfluff/sqlfluff/pull/6465) [@keraion](https://github.com/keraion)
* Add Implicit Indents to Qualify [#6438](https://github.com/sqlfluff/sqlfluff/pull/6438) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: Fix Select statement ordering [#6446](https://github.com/sqlfluff/sqlfluff/pull/6446) [@WittierDinosaur](https://github.com/WittierDinosaur)
* fixes #6457: databricks dialect alter table foo drop column bar [#6461](https://github.com/sqlfluff/sqlfluff/pull/6461) [@fstg1992](https://github.com/fstg1992)
* Switch from `appdirs` to `platformdirs` [#6399](https://github.com/sqlfluff/sqlfluff/pull/6399) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Impala: support CREATE TABLE AS SELECT [#6458](https://github.com/sqlfluff/sqlfluff/pull/6458) [@mrebaker](https://github.com/mrebaker)
* Databricks Dialect: Backticked function identifiers now parsable [#6453](https://github.com/sqlfluff/sqlfluff/pull/6453) [@fstg1992](https://github.com/fstg1992)
* Issue #6417: Leading -- MAGIC Cells don't break parsing of notebooks [#6454](https://github.com/sqlfluff/sqlfluff/pull/6454) [@fstg1992](https://github.com/fstg1992)
* Add "target_path" configuration to the dbt templater [#6423](https://github.com/sqlfluff/sqlfluff/pull/6423) [@wircho](https://github.com/wircho)
* Sparksql: Fix ordering of create table options [#6441](https://github.com/sqlfluff/sqlfluff/pull/6441) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Dialect: Impala [#6445](https://github.com/sqlfluff/sqlfluff/pull/6445) [@mrebaker](https://github.com/mrebaker)
* RF02: Allows for lambda functions in Databricks [#6444](https://github.com/sqlfluff/sqlfluff/pull/6444) [@keraion](https://github.com/keraion)
* SQLite: Support any order of VARYING/NATIVE in CHAR types [#6443](https://github.com/sqlfluff/sqlfluff/pull/6443) [@keraion](https://github.com/keraion)
* Snowflake: Allow literals in match_by_column_name [#6442](https://github.com/sqlfluff/sqlfluff/pull/6442) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Trino: Remove TemporaryTransientGrammar [#6440](https://github.com/sqlfluff/sqlfluff/pull/6440) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Mysql: Fix parsing of system variables [#6439](https://github.com/sqlfluff/sqlfluff/pull/6439) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Sparksql: Fix hint function for proper spacing [#6437](https://github.com/sqlfluff/sqlfluff/pull/6437) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Snowflake: Support ORDER BY boolean [#6435](https://github.com/sqlfluff/sqlfluff/pull/6435) [@WittierDinosaur](https://github.com/WittierDinosaur)
* TSQL: allow `NEXT VALUE FOR` use as expression [#6431](https://github.com/sqlfluff/sqlfluff/pull/6431) [@timz-st](https://github.com/timz-st)
* Prework for introducing mypyc [#6433](https://github.com/sqlfluff/sqlfluff/pull/6433) [@rogalski](https://github.com/rogalski)
* Fix pre-commit on main branch [#6432](https://github.com/sqlfluff/sqlfluff/pull/6432) [@rogalski](https://github.com/rogalski)
* Initial support for Starrocks dialect [#6415](https://github.com/sqlfluff/sqlfluff/pull/6415) [@maver1ck](https://github.com/maver1ck)
* Databricks: Parse Table Valued Functions [#6417](https://github.com/sqlfluff/sqlfluff/pull/6417) [@fstg1992](https://github.com/fstg1992)
* Snowflake: Support `PARTITION_TYPE` for `CREATE EXTERNAL TABLE` [#6422](https://github.com/sqlfluff/sqlfluff/pull/6422) [@ninazacharia-toast](https://github.com/ninazacharia-toast)
* Fix docs for CP04 config and add test cases [#6416](https://github.com/sqlfluff/sqlfluff/pull/6416) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix: Parse violations not being shown when run `fix` command with `--show-lint-violations` [#6382](https://github.com/sqlfluff/sqlfluff/pull/6382) [@joaopamaral](https://github.com/joaopamaral)
* RF01: refine support for dialects with dot access syntax [#6400](https://github.com/sqlfluff/sqlfluff/pull/6400) [@rogalski](https://github.com/rogalski)
* Add new `TYPE` property to Snowflake users [#6411](https://github.com/sqlfluff/sqlfluff/pull/6411) [@mroy-seedbox](https://github.com/mroy-seedbox)
* Document the config API [#6384](https://github.com/sqlfluff/sqlfluff/pull/6384) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Error handling for trying to render callable builtins #5463 [#6388](https://github.com/sqlfluff/sqlfluff/pull/6388) [@alanmcruickshank](https://github.com/alanmcruickshank)
* SQLite : Add `CREATE VIRTUAL TABLE`  Statement [#6406](https://github.com/sqlfluff/sqlfluff/pull/6406) [@R3gardless](https://github.com/R3gardless)
* Updated README with Table Of Contents [#6407](https://github.com/sqlfluff/sqlfluff/pull/6407) [@27Jashshah](https://github.com/27Jashshah)


## New Contributors
* [@27Jashshah](https://github.com/27Jashshah) made their first contribution in [#6407](https://github.com/sqlfluff/sqlfluff/pull/6407)
* [@joaopamaral](https://github.com/joaopamaral) made their first contribution in [#6382](https://github.com/sqlfluff/sqlfluff/pull/6382)
* [@ninazacharia-toast](https://github.com/ninazacharia-toast) made their first contribution in [#6422](https://github.com/sqlfluff/sqlfluff/pull/6422)
* [@fstg1992](https://github.com/fstg1992) made their first contribution in [#6417](https://github.com/sqlfluff/sqlfluff/pull/6417)
* [@maver1ck](https://github.com/maver1ck) made their first contribution in [#6415](https://github.com/sqlfluff/sqlfluff/pull/6415)
* [@timz-st](https://github.com/timz-st) made their first contribution in [#6431](https://github.com/sqlfluff/sqlfluff/pull/6431)
* [@mrebaker](https://github.com/mrebaker) made their first contribution in [#6445](https://github.com/sqlfluff/sqlfluff/pull/6445)
* [@wircho](https://github.com/wircho) made their first contribution in [#6423](https://github.com/sqlfluff/sqlfluff/pull/6423)
* [@LuigiCerone](https://github.com/LuigiCerone) made their first contribution in [#6459](https://github.com/sqlfluff/sqlfluff/pull/6459)
* [@V-D-L-P](https://github.com/V-D-L-P) made their first contribution in [#6467](https://github.com/sqlfluff/sqlfluff/pull/6467)
* [@WobblyRobbly](https://github.com/WobblyRobbly) made their first contribution in [#6473](https://github.com/sqlfluff/sqlfluff/pull/6473)
* [@danparizher](https://github.com/danparizher) made their first contribution in [#5266](https://github.com/sqlfluff/sqlfluff/pull/5266)

## [3.2.5] - 2024-10-25

## Highlights

This release is mostly bugfixes and dialect improvements. Notably:

* Whitespace handling improvements to `LT01` & `LT02`.
* Better error messages around trying to iterate on missing jinja variables.
* Better case sensitivity for `AL09`.
* Improved handling of jinja context in inline config directives.
* Enabling `AM02` for Trino and Snowflake.
* Handling potential collisions between `ST02` & `LT01`.
* Preventing false positives in AL05 with arrays.

There's also a bunch of documentation improvements in this release, including
guides on how to troubleshoot SQLFluff and how to write custom rules. Check
out https://docs.sqlfluff.com for more details.

We also saw **five** new contributors to the project this month. Welcome to
the project, and thanks for taking the time to contribute! 🎉🏆🎉

## What’s Changed

* Guides for custom rules and for troubleshooting [#6379](https://github.com/sqlfluff/sqlfluff/pull/6379) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Documentation and small overhaul of parametrized rule test cases [#6380](https://github.com/sqlfluff/sqlfluff/pull/6380) [@alanmcruickshank](https://github.com/alanmcruickshank)
* TSQL: add missing unreserved keyword NULLS (#5212) [#6390](https://github.com/sqlfluff/sqlfluff/pull/6390) [@simonhoerdumbonde](https://github.com/simonhoerdumbonde)
* Introducing SQLFluff Guru on Gurubase.io [#6373](https://github.com/sqlfluff/sqlfluff/pull/6373) [@kursataktas](https://github.com/kursataktas)
* Improve heuristics for inline config [#6391](https://github.com/sqlfluff/sqlfluff/pull/6391) [@rogalski](https://github.com/rogalski)
* Postgres: Handle expressions that occur in `IN` functions [#6393](https://github.com/sqlfluff/sqlfluff/pull/6393) [@keraion](https://github.com/keraion)
* Snowflake: Support bracketed lambda functions without datatypes [#6394](https://github.com/sqlfluff/sqlfluff/pull/6394) [@keraion](https://github.com/keraion)
* LT01: Add default config for `match_condition` to touch [#6395](https://github.com/sqlfluff/sqlfluff/pull/6395) [@keraion](https://github.com/keraion)
* Snowflake: Allow for additional `CONNECT BY` expressions that may use `PRIOR` [#6396](https://github.com/sqlfluff/sqlfluff/pull/6396) [@keraion](https://github.com/keraion)
* Details on debugging and setup for diff-quality [#6381](https://github.com/sqlfluff/sqlfluff/pull/6381) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix edge case in Jinja reindents [#6383](https://github.com/sqlfluff/sqlfluff/pull/6383) [@rogalski](https://github.com/rogalski)
* Support identifier clause for Databricks [#6377](https://github.com/sqlfluff/sqlfluff/pull/6377) [@PaulBurridge](https://github.com/PaulBurridge)
* Enable AM02 for snowflake and trino by default. [#6369](https://github.com/sqlfluff/sqlfluff/pull/6369) [@mchen-codaio](https://github.com/mchen-codaio)
* Postgres: Support identifiers in `ALTER DATABASE SET` [#6376](https://github.com/sqlfluff/sqlfluff/pull/6376) [@keraion](https://github.com/keraion)
* SparkSQL: Improved lexing and parsing of file literals [#6375](https://github.com/sqlfluff/sqlfluff/pull/6375) [@keraion](https://github.com/keraion)
* Fix Snowflake alter share [#6372](https://github.com/sqlfluff/sqlfluff/pull/6372) [@greg-finley](https://github.com/greg-finley)
* Resolve collision between ST02 and LT01 [#6366](https://github.com/sqlfluff/sqlfluff/pull/6366) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Prevent false positives with AL05 and array functions [#6365](https://github.com/sqlfluff/sqlfluff/pull/6365) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Handle iteration and getting undefined jinja variables [#6364](https://github.com/sqlfluff/sqlfluff/pull/6364) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Update documentation with new dialects [#6337](https://github.com/sqlfluff/sqlfluff/pull/6337) [@mchen-codaio](https://github.com/mchen-codaio)
* enable default values when creating databricks tables [#6362](https://github.com/sqlfluff/sqlfluff/pull/6362) [@VictorAtIfInsurance](https://github.com/VictorAtIfInsurance)
* Postgres :  Add `ALTER AGGREGATE` Statement [#6353](https://github.com/sqlfluff/sqlfluff/pull/6353) [@R3gardless](https://github.com/R3gardless)
* Revise AL09 (self aliasing) - stricter case sensitivity [#6333](https://github.com/sqlfluff/sqlfluff/pull/6333) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Make dbt `RelationEmulator` safely callable [#6358](https://github.com/sqlfluff/sqlfluff/pull/6358) [@mroy-seedbox](https://github.com/mroy-seedbox)

## New Contributors

* [@VictorAtIfInsurance](https://github.com/VictorAtIfInsurance) made their first contribution in [#6362](https://github.com/sqlfluff/sqlfluff/pull/6362)
* [@mchen-codaio](https://github.com/mchen-codaio) made their first contribution in [#6337](https://github.com/sqlfluff/sqlfluff/pull/6337)
* [@PaulBurridge](https://github.com/PaulBurridge) made their first contribution in [#6377](https://github.com/sqlfluff/sqlfluff/pull/6377)
* [@kursataktas](https://github.com/kursataktas) made their first contribution in [#6373](https://github.com/sqlfluff/sqlfluff/pull/6373)
* [@simonhoerdumbonde](https://github.com/simonhoerdumbonde) made their first contribution in [#6390](https://github.com/sqlfluff/sqlfluff/pull/6390)

## [3.2.4] - 2024-10-14

## Highlights

This release is almost all dialect fixes and bugfixes. Notably also, this
release brings official python 3.13 support too (although most users should
not realise any differences).

We also saw **two** new contributors to the project. Welcome
[@R3gardless](https://github.com/R3gardless)
& [@brandonschabell](https://github.com/brandonschabell)! 🎉🎉🎉

## What’s Changed

* Utilize a deepcopy of the config object when parsing files [#6344](https://github.com/sqlfluff/sqlfluff/pull/6344) [@brandonschabell](https://github.com/brandonschabell)
* Snowflake supports other literals in system functions [#6355](https://github.com/sqlfluff/sqlfluff/pull/6355) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake: Un-reserve CURRENT_USER [#6354](https://github.com/sqlfluff/sqlfluff/pull/6354) [@alanmcruickshank](https://github.com/alanmcruickshank)
* tsql: handle additional primary/foreign key options in constraints [#6347](https://github.com/sqlfluff/sqlfluff/pull/6347) [@keraion](https://github.com/keraion)
* Add `DROP COLUMN` support for multiple dialects [#6348](https://github.com/sqlfluff/sqlfluff/pull/6348) [@keraion](https://github.com/keraion)
* TSQL: allow `UPDATE` to be a function name [#6349](https://github.com/sqlfluff/sqlfluff/pull/6349) [@keraion](https://github.com/keraion)
* tsql: allow both on delete and on update in a `reference_constraint` [#6346](https://github.com/sqlfluff/sqlfluff/pull/6346) [@keraion](https://github.com/keraion)
* Postgres : Allow Extensions with Special Characters in Name [#6345](https://github.com/sqlfluff/sqlfluff/pull/6345) [@R3gardless](https://github.com/R3gardless)
* Fix `tox` command in test/fixtures/dialects/README.md [#6342](https://github.com/sqlfluff/sqlfluff/pull/6342) [@R3gardless](https://github.com/R3gardless)
* Revise dbt warnings when a file fails to compile [#6338](https://github.com/sqlfluff/sqlfluff/pull/6338) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Postgres: Add `CREATE FOREIGN DATA WRAPPER` statement [#6335](https://github.com/sqlfluff/sqlfluff/pull/6335) [@keraion](https://github.com/keraion)
* Trino: Add some support to `json_query` functions [#6336](https://github.com/sqlfluff/sqlfluff/pull/6336) [@keraion](https://github.com/keraion)
* Handle deprecation warning of "fork" [#6332](https://github.com/sqlfluff/sqlfluff/pull/6332) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Python 3.13 support and make it default for test coverage [#6269](https://github.com/sqlfluff/sqlfluff/pull/6269) [@alanmcruickshank](https://github.com/alanmcruickshank)
* ST06 - Fix union of CTE/Subquery [#6298](https://github.com/sqlfluff/sqlfluff/pull/6298) [@rogalski](https://github.com/rogalski)
* Refactor timestamp grammar [#6331](https://github.com/sqlfluff/sqlfluff/pull/6331) [@greg-finley](https://github.com/greg-finley)

## New Contributors

* [@R3gardless](https://github.com/R3gardless) made their first contribution in [#6342](https://github.com/sqlfluff/sqlfluff/pull/6342)
* [@brandonschabell](https://github.com/brandonschabell) made their first contribution in [#6344](https://github.com/sqlfluff/sqlfluff/pull/6344)

## [3.2.3] - 2024-10-10

## Highlights

This is another release of dialect improvements and rule bugfixes. Notably:

* More robust algorithms for the indentation of Jinja template tags in `LT02`.
* The `github-annotation-native` format option now has _groups_ for each filename.

There's also a refactor of where we guides and howtos in the docs. Keep an eye
on that section going forward for more information about best practice and
troubleshooting for SQLFluff.

Even in this small PR, we've seen **two** new contributors. Welcome
[@nspcc-cm](https://github.com/nspcc-cm) & [@rogalski](https://github.com/rogalski)
to the project!

## What’s Changed

* BigQuery: Support Tuple syntax in other locations [#6328](https://github.com/sqlfluff/sqlfluff/pull/6328) [@keraion](https://github.com/keraion)
* Trino: Fix rule interactions with lambda functions [#6327](https://github.com/sqlfluff/sqlfluff/pull/6327) [@keraion](https://github.com/keraion)
* Resolve some more edge cases in LT02 [#6324](https://github.com/sqlfluff/sqlfluff/pull/6324) [@alanmcruickshank](https://github.com/alanmcruickshank)
* RF05 - fine tuning for snowflake dialect [#6297](https://github.com/sqlfluff/sqlfluff/pull/6297) [@rogalski](https://github.com/rogalski)
* Indentation: `UPDATE` and `RETURNING` clauses [#6314](https://github.com/sqlfluff/sqlfluff/pull/6314) [@keraion](https://github.com/keraion)
* Postgres: Fix lexing some JSON operators [#6323](https://github.com/sqlfluff/sqlfluff/pull/6323) [@keraion](https://github.com/keraion)
* Add support for `grant monitor on user ...` in Snowflake dialect [#6322](https://github.com/sqlfluff/sqlfluff/pull/6322) [@mroy-seedbox](https://github.com/mroy-seedbox)
* Exclude templated casts from CV11 [#6320](https://github.com/sqlfluff/sqlfluff/pull/6320) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake allow double-quoted comments [#6318](https://github.com/sqlfluff/sqlfluff/pull/6318) [@greg-finley](https://github.com/greg-finley)
* Databricks materialized view [#6319](https://github.com/sqlfluff/sqlfluff/pull/6319) [@greg-finley](https://github.com/greg-finley)
* Allow double quotes to be escaped by writing twice [#6316](https://github.com/sqlfluff/sqlfluff/pull/6316) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Resolve an oscillation bug with LT02 [#6306](https://github.com/sqlfluff/sqlfluff/pull/6306) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Create a "Guides and Howtos" section of the docs. [#6301](https://github.com/sqlfluff/sqlfluff/pull/6301) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add groups to the `github-annotation-native` format option. [#6312](https://github.com/sqlfluff/sqlfluff/pull/6312) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake: Support CTEs and multiple orders of CopyOptions in COPY INTO [#6313](https://github.com/sqlfluff/sqlfluff/pull/6313) [@keraion](https://github.com/keraion)
* Allow expressions in ORDER BY for clickhouse [#6311](https://github.com/sqlfluff/sqlfluff/pull/6311) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake: support temp UDFs [#6309](https://github.com/sqlfluff/sqlfluff/pull/6309) [@rogalski](https://github.com/rogalski)
* fix: tsql create function syntax corrections [#6289](https://github.com/sqlfluff/sqlfluff/pull/6289) [@nspcc-cm](https://github.com/nspcc-cm)

## New Contributors

* [@nspcc-cm](https://github.com/nspcc-cm) made their first contribution in [#6289](https://github.com/sqlfluff/sqlfluff/pull/6289)
* [@rogalski](https://github.com/rogalski) made their first contribution in [#6309](https://github.com/sqlfluff/sqlfluff/pull/6309)

## [3.2.2] - 2024-10-07

## Highlights

This is a hotfix release to resolve an issue with the JJ01 rule when running
in parallel mode.

## What’s Changed

* Hotfix for JJ01 [#6304](https://github.com/sqlfluff/sqlfluff/pull/6304) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add note on 3.0.x to main docs page. [#6302](https://github.com/sqlfluff/sqlfluff/pull/6302) [@alanmcruickshank](https://github.com/alanmcruickshank)

## [3.2.1] - 2024-10-06

## Highlights

This release is primarily housekeeping, bugfixes and dialect improvements.
More specifically:

* Resolving regressions regressions in `JJ01`, filename extension handling
  and the treatment of unfixable/unparsable files, which have been noticed
  with recent releases.
* Resolving bugs in `LT07` & `LT12` which relate to jinja whitespace control.
* More robust support for arbitrary methods on the `ref` and `source` macros
  for the dbt templater.

There's also dialect improvements for BigQuery, TSQL, MySQL, MariaDB,
Snowflake, DuckDB, Databricks, Postgres, Teradata, Exasol & Vertica.

We also saw **six** new contributors merge their first pull request as part
of this release. Welcome to the project! 🎉🏆🎉

## What’s Changed

* Postgres: Support walrus operator named arguments [#6299](https://github.com/sqlfluff/sqlfluff/pull/6299) [@keraion](https://github.com/keraion)
* TSQL: handle nested joins, RF01 better aliasing [#6300](https://github.com/sqlfluff/sqlfluff/pull/6300) [@keraion](https://github.com/keraion)
* Exclude Macros - Allow multiple paths. [#6221](https://github.com/sqlfluff/sqlfluff/pull/6221) [@culpgrant](https://github.com/culpgrant)
* Dededuplicate rule ignore docs [#6296](https://github.com/sqlfluff/sqlfluff/pull/6296) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Bugfix for LT07 with consumed newlines. [#6294](https://github.com/sqlfluff/sqlfluff/pull/6294) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Bugfix for LT12 with jinja whitespace consumption [#6292](https://github.com/sqlfluff/sqlfluff/pull/6292) [@alanmcruickshank](https://github.com/alanmcruickshank)
* RF02: Ignore `DECLARE` variables in BigQuery [#6295](https://github.com/sqlfluff/sqlfluff/pull/6295) [@keraion](https://github.com/keraion)
* Bugfix for JJ01 in parallel mode [#6293](https://github.com/sqlfluff/sqlfluff/pull/6293) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Allow arbitrary attributes & methods for `ThisEmulator` [#6254](https://github.com/sqlfluff/sqlfluff/pull/6254) [@mroy-seedbox](https://github.com/mroy-seedbox)
* RF05: Add `table_aliases` option [#6273](https://github.com/sqlfluff/sqlfluff/pull/6273) [@keraion](https://github.com/keraion)
* BigQuery: Add support for concatenating in `EXECUTE IMMEDIATE` [#6287](https://github.com/sqlfluff/sqlfluff/pull/6287) [@keraion](https://github.com/keraion)
* BigQuery: Add support for `SET` with system variables [#6288](https://github.com/sqlfluff/sqlfluff/pull/6288) [@keraion](https://github.com/keraion)
* Plugins: Migrate example plugin to `pyproject.toml` [#6286](https://github.com/sqlfluff/sqlfluff/pull/6286) [@keraion](https://github.com/keraion)
* TSQL: Add DATETRUC to date_part_function_name list [#6283](https://github.com/sqlfluff/sqlfluff/pull/6283) [@paysni](https://github.com/paysni)
* MySQL Alter table convert to character set [#6277](https://github.com/sqlfluff/sqlfluff/pull/6277) [@greg-finley](https://github.com/greg-finley)
* Remove dependency on coveralls. [#6284](https://github.com/sqlfluff/sqlfluff/pull/6284) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Test dbt Templater Plugin with dbt 1.9.0 [#6280](https://github.com/sqlfluff/sqlfluff/pull/6280) [@edgarrmondragon](https://github.com/edgarrmondragon)
* AM06: Ignore array expressions in BigQuery [#6276](https://github.com/sqlfluff/sqlfluff/pull/6276) [@keraion](https://github.com/keraion)
* Add mariadb to issue labeler [#6278](https://github.com/sqlfluff/sqlfluff/pull/6278) [@greg-finley](https://github.com/greg-finley)
* BigQuery: Add `GROUPING SETS` clause [#6275](https://github.com/sqlfluff/sqlfluff/pull/6275) [@keraion](https://github.com/keraion)
* Snowflake: Support `ARRAY` types [#6272](https://github.com/sqlfluff/sqlfluff/pull/6272) [@keraion](https://github.com/keraion)
* Move most of the config validation settings out into rule bundles. [#6262](https://github.com/sqlfluff/sqlfluff/pull/6262) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Revise warnings with fixing unfixable files. [#6257](https://github.com/sqlfluff/sqlfluff/pull/6257) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Strict mypy on `sqlfluff.core` [#6246](https://github.com/sqlfluff/sqlfluff/pull/6246) [@alanmcruickshank](https://github.com/alanmcruickshank)
* DuckDB: Add `DROP MACRO` [#6270](https://github.com/sqlfluff/sqlfluff/pull/6270) [@keraion](https://github.com/keraion)
* Added Support for Databricks SQL Notebook Cells [#6267](https://github.com/sqlfluff/sqlfluff/pull/6267) [@gabepesco](https://github.com/gabepesco)
* dbt templater `pyproject.toml` nits [#6268](https://github.com/sqlfluff/sqlfluff/pull/6268) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add UTF8 support for identifiers in Vertica dialect [#6183](https://github.com/sqlfluff/sqlfluff/pull/6183) [@troshnev](https://github.com/troshnev)
* Almost all of `util` up to strict typing [#6263](https://github.com/sqlfluff/sqlfluff/pull/6263) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Update link to diff-cover docs [#6256](https://github.com/sqlfluff/sqlfluff/pull/6256) [@alanmcruickshank](https://github.com/alanmcruickshank)
* MySQL: AL09 handle double quoted identifiers [#6249](https://github.com/sqlfluff/sqlfluff/pull/6249) [@keraion](https://github.com/keraion)
* fix: complex file extensions discovery [#6228](https://github.com/sqlfluff/sqlfluff/pull/6228) [@Clepech](https://github.com/Clepech)
* fix RF06 issue in postgres naked identifier regex [#6247](https://github.com/sqlfluff/sqlfluff/pull/6247) [@fvankrieken](https://github.com/fvankrieken)
* Strict typing for `sqlfluff.core.linter` [#6240](https://github.com/sqlfluff/sqlfluff/pull/6240) [@alanmcruickshank](https://github.com/alanmcruickshank)
* DuckDB: Fixed `DatatypeSegment` references [#6244](https://github.com/sqlfluff/sqlfluff/pull/6244) [@keraion](https://github.com/keraion)
* Postgres: Support `SET` with double quoted identifiers [#6243](https://github.com/sqlfluff/sqlfluff/pull/6243) [@keraion](https://github.com/keraion)
* Consolidate Teradata tests [#6241](https://github.com/sqlfluff/sqlfluff/pull/6241) [@greg-finley](https://github.com/greg-finley)
* RF02: Ignore alias references that are self-inner [#6242](https://github.com/sqlfluff/sqlfluff/pull/6242) [@keraion](https://github.com/keraion)
* Add additional CREATE TABLE support for Databricks [#6216](https://github.com/sqlfluff/sqlfluff/pull/6216) [@pahunter90](https://github.com/pahunter90)
* Complete the support for PIVOT in Snowflake dialect [#6217](https://github.com/sqlfluff/sqlfluff/pull/6217) [@fpsebastiam](https://github.com/fpsebastiam)
* Exasol - allow function calls in values clause [#6226](https://github.com/sqlfluff/sqlfluff/pull/6226) [@stephnan](https://github.com/stephnan)
* Snowflake: Support defining virtual columns [#6237](https://github.com/sqlfluff/sqlfluff/pull/6237) [@babak-l1](https://github.com/babak-l1)
* Teradata order of VOLATILE and MULTISET [#6233](https://github.com/sqlfluff/sqlfluff/pull/6233) [@greg-finley](https://github.com/greg-finley)
* Remove duplicate timing columns from the timing records [#6229](https://github.com/sqlfluff/sqlfluff/pull/6229) [@Tenzer](https://github.com/Tenzer)
* Fix time travel clauses in Snowflake dialect [#6230](https://github.com/sqlfluff/sqlfluff/pull/6230) [@fpsebastiam](https://github.com/fpsebastiam)


## New Contributors
* [@fpsebastiam](https://github.com/fpsebastiam) made their first contribution in [#6230](https://github.com/sqlfluff/sqlfluff/pull/6230)
* [@Tenzer](https://github.com/Tenzer) made their first contribution in [#6229](https://github.com/sqlfluff/sqlfluff/pull/6229)
* [@Clepech](https://github.com/Clepech) made their first contribution in [#6228](https://github.com/sqlfluff/sqlfluff/pull/6228)
* [@troshnev](https://github.com/troshnev) made their first contribution in [#6183](https://github.com/sqlfluff/sqlfluff/pull/6183)
* [@gabepesco](https://github.com/gabepesco) made their first contribution in [#6267](https://github.com/sqlfluff/sqlfluff/pull/6267)
* [@mroy-seedbox](https://github.com/mroy-seedbox) made their first contribution in [#6254](https://github.com/sqlfluff/sqlfluff/pull/6254)

## [3.2.0] - 2024-09-18

## Highlights

This release brings a few minor breaking changes, both for the core project
and for the dbt templater. For the main project:

* Resolving an issue with the spacing of functions (LT01), which
  involved a change to how functions are parsed. If your project relies
  on the specific parsing of functions, the bracketed arguments are now
  wrapped in a `function_contents` object. We recommend that you examine
  the new parsing structure using this new release in testing first.

* `RF06` (`references.quoting`) is now case sensitive when removing
  quotes which are detected as unnecessary. This rule has also been re-enabled
  by default for Snowflake and Postgres where it had previously been disabled
  (for the reason that in the past it hadn't been appropriately case
  sensitive). Treatment for totally case-insensitive dialects like DuckDB
  and SparkSQL have also been included. Please check the new documentation
  for this rule (which is much more explicit now), for details related to
  your dialect.

* Patterns equivalent to those from `.sqlfluffignore` can now be included
  in `.sqlfluff` and `pyproject.toml` files.

* Using the `python` templater, users now have an option to include variables
  which include a dot in the path, like `{{ foo.bar }}` using a special
  `sqlfluff` context variable.

* Significant changes under the hood to the handling of configuration files.
  Most of these should not be visible to end users, but for anyone integrating
  SQLFluff into a larger project and relying on native file loading may need
  to refactor their project for this release. Most notably here, for maintainers
  of plugins, the `ConfigLoader` class has been deprecated, and plugins should
  instead call the config loading functions directly. See the example plugin
  for details.

* Documentation, especially for dialects, has been significantly improved.
  Documentation for `CP02` (`capitalisation.identifiers`) has also been
  clarified to make it's implication for references and aliases more clear.

* During testing, to isolate the effect of specific rules, there's a new
  CLI option `--disable-noqa-except` which allows all `noqa` options to
  be ignored _except_ the ones provided in this option.

For the dbt templater:

* Support for dbt 1.1-1.3 has been removed. All have been in End of Life (EOL)
  support by dbtlabs for almost two years. They are also poorly supported by
  other projects and tools.

* The dbt templater has been migrated to use `pyproject.toml`.

* Handling of errors and exceptions raised within dbt has had an overhaul.
  Users may see a slightly different presentation of errors, but the overall
  stability should be more robust.

In addition to those changes, there have been too many dialect contributions
and bugfixes  to mention specifically. We've also seen **six** people make their
first contributions to the project as part of preparing for this release! 🎉🏆🎉.

## What’s Changed

* Handle multi-processing dbt exceptions much better. [#6138](https://github.com/sqlfluff/sqlfluff/pull/6138) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Support variables with dot in python templater [#5872](https://github.com/sqlfluff/sqlfluff/pull/5872) [@timchurch](https://github.com/timchurch)
* Add postgres normalization operator support [#6211](https://github.com/sqlfluff/sqlfluff/pull/6211) [@fnimick](https://github.com/fnimick)
* Fix patch will anchor on first buffer insertion point [#6212](https://github.com/sqlfluff/sqlfluff/pull/6212) [@keraion](https://github.com/keraion)
* Allow ignore patterns in other config files. [#6130](https://github.com/sqlfluff/sqlfluff/pull/6130) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Strict typing in `config` and `helpers`. [#6206](https://github.com/sqlfluff/sqlfluff/pull/6206) [@alanmcruickshank](https://github.com/alanmcruickshank)
* TSQL: Support multiple options in `SET` statement [#6205](https://github.com/sqlfluff/sqlfluff/pull/6205) [@keraion](https://github.com/keraion)
* DuckDB: Support `CREATE TYPE` statement [#6204](https://github.com/sqlfluff/sqlfluff/pull/6204) [@keraion](https://github.com/keraion)
* Update Slack link [#6203](https://github.com/sqlfluff/sqlfluff/pull/6203) [@greg-finley](https://github.com/greg-finley)
* Add quoted literal checking for Snowflake TARGET_LAG in dynamic tables. [#6201](https://github.com/sqlfluff/sqlfluff/pull/6201) [@mvastarelli](https://github.com/mvastarelli)
* Databricks: Support `COMMENT ON` statement [#6196](https://github.com/sqlfluff/sqlfluff/pull/6196) [@keraion](https://github.com/keraion)
* DuckDB: Support `STRUCT` datatype [#6198](https://github.com/sqlfluff/sqlfluff/pull/6198) [@keraion](https://github.com/keraion)
* Deprecate the `ConfigLoader` [#6177](https://github.com/sqlfluff/sqlfluff/pull/6177) [@alanmcruickshank](https://github.com/alanmcruickshank)
* DuckDB: Support `CREATE MACRO`/`CREATE FUNCTION` [#6194](https://github.com/sqlfluff/sqlfluff/pull/6194) [@keraion](https://github.com/keraion)
* DuckDB: Support functions with walrus operators [#6193](https://github.com/sqlfluff/sqlfluff/pull/6193) [@keraion](https://github.com/keraion)
* Add volume syntax support for Databricks [#6179](https://github.com/sqlfluff/sqlfluff/pull/6179) [@TheCleric](https://github.com/TheCleric)
* Handle errors better in AL09 [#6186](https://github.com/sqlfluff/sqlfluff/pull/6186) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add support for managed locations to databricks dialect schemas [#6182](https://github.com/sqlfluff/sqlfluff/pull/6182) [@TheCleric](https://github.com/TheCleric)
* MYSQL: Create Table Optional AS [#6109](https://github.com/sqlfluff/sqlfluff/pull/6109) [@WittierDinosaur](https://github.com/WittierDinosaur)
* More dialect documentation [#6165](https://github.com/sqlfluff/sqlfluff/pull/6165) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Better documentation on how to cross reference rules and fix a few. [#6162](https://github.com/sqlfluff/sqlfluff/pull/6162) [@alanmcruickshank](https://github.com/alanmcruickshank)
* RF06: Case Sensitivity [#6173](https://github.com/sqlfluff/sqlfluff/pull/6173) [@alanmcruickshank](https://github.com/alanmcruickshank)
* SparkSQL/Databricks: Support for `VARIANT` type [#6167](https://github.com/sqlfluff/sqlfluff/pull/6167) [@keraion](https://github.com/keraion)
* sparksql: Allow `INSERT OVERWRITE` after a CTE [#6172](https://github.com/sqlfluff/sqlfluff/pull/6172) [@keraion](https://github.com/keraion)
* postgres: Add `SET CONSTRAINTS` statement [#6171](https://github.com/sqlfluff/sqlfluff/pull/6171) [@keraion](https://github.com/keraion)
* TSQL: Fix `MERGE` without a target alias [#6170](https://github.com/sqlfluff/sqlfluff/pull/6170) [@keraion](https://github.com/keraion)
* TSQL: add `OFFSET` and `FETCH` [#6169](https://github.com/sqlfluff/sqlfluff/pull/6169) [@keraion](https://github.com/keraion)
* postgres: Add support for `SUBSCRIPTION` statements [#6168](https://github.com/sqlfluff/sqlfluff/pull/6168) [@keraion](https://github.com/keraion)
* Duckdb: Add support for list comprehensions [#6166](https://github.com/sqlfluff/sqlfluff/pull/6166) [@keraion](https://github.com/keraion)
* Update Docs and tests for CP02 [#6163](https://github.com/sqlfluff/sqlfluff/pull/6163) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Cached property in RF06 rather than DIY [#6164](https://github.com/sqlfluff/sqlfluff/pull/6164) [@alanmcruickshank](https://github.com/alanmcruickshank)
* CI: Update `util.py` for dbt templater `pyproject.toml` [#6160](https://github.com/sqlfluff/sqlfluff/pull/6160) [@keraion](https://github.com/keraion)
* Auto generate dialect docs [#6153](https://github.com/sqlfluff/sqlfluff/pull/6153) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Deprecate support for dbt 1.1-1.3 [#6159](https://github.com/sqlfluff/sqlfluff/pull/6159) [@WittierDinosaur](https://github.com/WittierDinosaur)
* ST08: Ignore `DISTINCT`s with subqueries [#6146](https://github.com/sqlfluff/sqlfluff/pull/6146) [@keraion](https://github.com/keraion)
* Duckdb: Fix Create View coverage [#6158](https://github.com/sqlfluff/sqlfluff/pull/6158) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Snowflake: Support Password Policies [#6154](https://github.com/sqlfluff/sqlfluff/pull/6154) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: Allow negative integers in sequences [#6111](https://github.com/sqlfluff/sqlfluff/pull/6111) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: Add SHOW Statement [#6110](https://github.com/sqlfluff/sqlfluff/pull/6110) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Migrate dbt templater to pyproject.toml [#6155](https://github.com/sqlfluff/sqlfluff/pull/6155) [@keraion](https://github.com/keraion)
* Snowflake: Add DEFAULT option for function parameters [#6145](https://github.com/sqlfluff/sqlfluff/pull/6145) [@keraion](https://github.com/keraion)
* Snowflake: fixes parsing for INCLUDE_METADATA in COPY INTO statement [#6150](https://github.com/sqlfluff/sqlfluff/pull/6150) [@jcrobak](https://github.com/jcrobak)
* [SNOWFLAKE] Adding support for extended constraint definitions [#6151](https://github.com/sqlfluff/sqlfluff/pull/6151) [@babak-l1](https://github.com/babak-l1)
* Snowflake: fixes parsing for PARSE_HEADER in FILE FORMAT statement [#6149](https://github.com/sqlfluff/sqlfluff/pull/6149) [@jcrobak](https://github.com/jcrobak)
* fix: avoid strip_newlines when encounter comments in inline segments [#6140](https://github.com/sqlfluff/sqlfluff/pull/6140) [@Cynthia-Cheng](https://github.com/Cynthia-Cheng)
* More robust exception handling for dbt. [#6144](https://github.com/sqlfluff/sqlfluff/pull/6144) [@alanmcruickshank](https://github.com/alanmcruickshank)
* postgres: Add `ENCRYPTED PASSWORD` option in `CREATE USER` [#6143](https://github.com/sqlfluff/sqlfluff/pull/6143) [@keraion](https://github.com/keraion)
* Fix support of INTERVAL in ClickHouse [#6112](https://github.com/sqlfluff/sqlfluff/pull/6112) [@Pavel-Strybuk](https://github.com/Pavel-Strybuk)
* Add support for Snowflake Higher-Order Functions [#6136](https://github.com/sqlfluff/sqlfluff/pull/6136) [@amardatar](https://github.com/amardatar)
* Method extraction and more robust typing in config. [#6135](https://github.com/sqlfluff/sqlfluff/pull/6135) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add missing databricks and sparksql ALTER statements [#6102](https://github.com/sqlfluff/sqlfluff/pull/6102) [@pahunter90](https://github.com/pahunter90)
* fix: program_counter move in JinjaTracer (#6121) [#6123](https://github.com/sqlfluff/sqlfluff/pull/6123) [@Cynthia-Cheng](https://github.com/Cynthia-Cheng)
* CI: allow hidden file upload for coverage files [#6139](https://github.com/sqlfluff/sqlfluff/pull/6139) [@keraion](https://github.com/keraion)
* Fix: added DOWNSTREAM keyword for TARGET_LAG on dynamic tables in Snowflake. [#6131](https://github.com/sqlfluff/sqlfluff/pull/6131) [@mvastarelli](https://github.com/mvastarelli)
* Trino Dialect: update ARRAY type handling [#6127](https://github.com/sqlfluff/sqlfluff/pull/6127) [@kirkhansen](https://github.com/kirkhansen)
* Split apart config module [#6128](https://github.com/sqlfluff/sqlfluff/pull/6128) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add option for allowing only a subset of rules for noqa [#6115](https://github.com/sqlfluff/sqlfluff/pull/6115) [@keraion](https://github.com/keraion)
* TSQL: Allow for empty catch block in try-catch [#6116](https://github.com/sqlfluff/sqlfluff/pull/6116) [@keraion](https://github.com/keraion)
* Change evaluation order of literals before column refs in bracketed, delimited expressions [#6117](https://github.com/sqlfluff/sqlfluff/pull/6117) [@keraion](https://github.com/keraion)
* Fix spacing rules for functions [#5809](https://github.com/sqlfluff/sqlfluff/pull/5809) [@WittierDinosaur](https://github.com/WittierDinosaur)
* SQLite: Add conflict_clause to unique table constraint [#6106](https://github.com/sqlfluff/sqlfluff/pull/6106) [@WittierDinosaur](https://github.com/WittierDinosaur)
* SQLite: Support Raise Function [#6108](https://github.com/sqlfluff/sqlfluff/pull/6108) [@WittierDinosaur](https://github.com/WittierDinosaur)
* SQLite: Create Trigger WHEN optionally bracketed [#6107](https://github.com/sqlfluff/sqlfluff/pull/6107) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Snowflake: Added `INTERVAL`s to Frame Clause [#6105](https://github.com/sqlfluff/sqlfluff/pull/6105) [@keraion](https://github.com/keraion)
* Postgres: Add `IS UNKNOWN`  [#6094](https://github.com/sqlfluff/sqlfluff/pull/6094) [@keraion](https://github.com/keraion)
* RF02: Handle subquery column qualification [#6091](https://github.com/sqlfluff/sqlfluff/pull/6091) [@keraion](https://github.com/keraion)
* tsql: Allow leading dots in table references [#6093](https://github.com/sqlfluff/sqlfluff/pull/6093) [@keraion](https://github.com/keraion)


## New Contributors
* [@mvastarelli](https://github.com/mvastarelli) made their first contribution in [#6131](https://github.com/sqlfluff/sqlfluff/pull/6131)
* [@Cynthia-Cheng](https://github.com/Cynthia-Cheng) made their first contribution in [#6123](https://github.com/sqlfluff/sqlfluff/pull/6123)
* [@pahunter90](https://github.com/pahunter90) made their first contribution in [#6102](https://github.com/sqlfluff/sqlfluff/pull/6102)
* [@amardatar](https://github.com/amardatar) made their first contribution in [#6136](https://github.com/sqlfluff/sqlfluff/pull/6136)
* [@jcrobak](https://github.com/jcrobak) made their first contribution in [#6149](https://github.com/sqlfluff/sqlfluff/pull/6149)
* [@babak-l1](https://github.com/babak-l1) made their first contribution in [#6151](https://github.com/sqlfluff/sqlfluff/pull/6151)

## [3.1.1] - 2024-08-20

## Highlights

This release brings a bumper lot of bugfixes, dialect improvements and other
minor improvements across the board. Most notably:

* A rework of the structure of the docs. **NOTE**: This does change the url
  of some docs pages, but to prevent future moves, we've also provided
  permalinks to most important pages and rules. See the `conf.py` file in
  the `docs` folder for a full list of permalinks.
* Solving rule conflicts between LT02 & LT02.
* Bugfixes to AM07, CV11, ST03, ST05 & RF03,
* Removes some redundant dependencies in for the dbt templater (which haven't
  been required for some time, but have been included in the install dependencies).
  Specifically: `markupsafe`, `ruamel.yaml`, `pydantic` & `rich`.
* And too many dialect improvements to summarise!

We've also seen **eleven** new contributors to the project! Thanks to all of them
for taking the time to contribute. 🎉🎉🏆🎉🎉

## What’s Changed

* dbt Templater: Increase `dbt deps` test fixture timeout [#6088](https://github.com/sqlfluff/sqlfluff/pull/6088) [@keraion](https://github.com/keraion)
* SparkSQL + Databricks: Add support for raw string literals [#6089](https://github.com/sqlfluff/sqlfluff/pull/6089) [@D-to-the-K](https://github.com/D-to-the-K)
* fixes #4855 - Add DECLARE statement in snowflake dialect [#6059](https://github.com/sqlfluff/sqlfluff/pull/6059) [@YungChunLu](https://github.com/YungChunLu)
* Adding CTE to mysql views [#6077](https://github.com/sqlfluff/sqlfluff/pull/6077) [@gone](https://github.com/gone)
* Rationalise config discovery routines. [#6080](https://github.com/sqlfluff/sqlfluff/pull/6080) [@alanmcruickshank](https://github.com/alanmcruickshank)
* fix(dialect-trino): Trino ROW datatype definition in queries [#6085](https://github.com/sqlfluff/sqlfluff/pull/6085) [@bonisb](https://github.com/bonisb)
* Databricks: Add support for GROUP BY ALL [#6082](https://github.com/sqlfluff/sqlfluff/pull/6082) [@D-to-the-K](https://github.com/D-to-the-K)
* fix(clickhouse): add support for tuple() and ENGINE MergeTree [#6079](https://github.com/sqlfluff/sqlfluff/pull/6079) [@ogirardot](https://github.com/ogirardot)
* Add perma-links for rules [#6066](https://github.com/sqlfluff/sqlfluff/pull/6066) [@alanmcruickshank](https://github.com/alanmcruickshank)
* fix(clickhouse): add support for rename statement [#6073](https://github.com/sqlfluff/sqlfluff/pull/6073) [@ogirardot](https://github.com/ogirardot)
* fix(clickhouse): add support for INTO OUTFILE and supported FORMATs [#6065](https://github.com/sqlfluff/sqlfluff/pull/6065) [@ogirardot](https://github.com/ogirardot)
* LT04: Fix indentation conflict with LT02 [#6068](https://github.com/sqlfluff/sqlfluff/pull/6068) [@keraion](https://github.com/keraion)
* pre-commit: Disable progress bar [#6069](https://github.com/sqlfluff/sqlfluff/pull/6069) [@keraion](https://github.com/keraion)
* feat(clickhouse): add support for decimal(x,y), decimal32(x) and match [#6063](https://github.com/sqlfluff/sqlfluff/pull/6063) [@ogirardot](https://github.com/ogirardot)
* Big docs refactor. [#6052](https://github.com/sqlfluff/sqlfluff/pull/6052) [@alanmcruickshank](https://github.com/alanmcruickshank)
* ST05: Handle set statement's subsequent queries [#6062](https://github.com/sqlfluff/sqlfluff/pull/6062) [@keraion](https://github.com/keraion)
* fix(clickhouse): add support for limit by and bracketed format [#6061](https://github.com/sqlfluff/sqlfluff/pull/6061) [@ogirardot](https://github.com/ogirardot)
* fix(clickhouse): add support for DateTime64(precision, tz) and Tuples() [#6060](https://github.com/sqlfluff/sqlfluff/pull/6060) [@ogirardot](https://github.com/ogirardot)
* Copy statement postgres v9 compatibility support [#5181](https://github.com/sqlfluff/sqlfluff/pull/5181) [@Fullcure3](https://github.com/Fullcure3)
* Run dbt tests in py312 by default [#5861](https://github.com/sqlfluff/sqlfluff/pull/5861) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Extract path discovery routines from config and linter. [#6057](https://github.com/sqlfluff/sqlfluff/pull/6057) [@alanmcruickshank](https://github.com/alanmcruickshank)
* MySQL: Added SET TRANSACTION parsing [#5781](https://github.com/sqlfluff/sqlfluff/pull/5781) [@Xemptuous](https://github.com/Xemptuous)
* Support declare or replace variable statement for Databricks dialect [#6054](https://github.com/sqlfluff/sqlfluff/pull/6054) [@urosstan-db](https://github.com/urosstan-db)
* Exclude Macros from a path provided [#6031](https://github.com/sqlfluff/sqlfluff/pull/6031) [@culpgrant](https://github.com/culpgrant)
* ST03: Detect CTE usage in nested `WITH` clauses [#6017](https://github.com/sqlfluff/sqlfluff/pull/6017) [@keraion](https://github.com/keraion)
* TRINO: support FILTER after WITHIN GROUP agg expression [#6056](https://github.com/sqlfluff/sqlfluff/pull/6056) [@rileymcdowell](https://github.com/rileymcdowell)
* Fix/snowflake double quotes [#5727](https://github.com/sqlfluff/sqlfluff/pull/5727) [@Starstruckk](https://github.com/Starstruckk)
* bq_table_function : Added functionality to parse table functionsin BigQuery [#5480](https://github.com/sqlfluff/sqlfluff/pull/5480) [@moh-lch](https://github.com/moh-lch)
* Fix Athena Partitioned By format for iceberg tables [#5399](https://github.com/sqlfluff/sqlfluff/pull/5399) [@jverhoeks](https://github.com/jverhoeks)
* fix: redshift dialect, EXTENSION added [#6025](https://github.com/sqlfluff/sqlfluff/pull/6025) [@rafalbog](https://github.com/rafalbog)
* Fix ignored inline rule overrides (#5697) [#6010](https://github.com/sqlfluff/sqlfluff/pull/6010) [@alesbukovsky](https://github.com/alesbukovsky)
* Update the docs on RF03 [#6051](https://github.com/sqlfluff/sqlfluff/pull/6051) [@alanmcruickshank](https://github.com/alanmcruickshank)
* RF03: Fixed some subquery reference scenarios [#6046](https://github.com/sqlfluff/sqlfluff/pull/6046) [@keraion](https://github.com/keraion)
* CV11: Remove rogue print statement [#6047](https://github.com/sqlfluff/sqlfluff/pull/6047) [@keraion](https://github.com/keraion)
* Snowflake: fixes parsing for AGGREGATE in CREATE FUNCTION statement [#6049](https://github.com/sqlfluff/sqlfluff/pull/6049) [@hawle](https://github.com/hawle)
* Snowflake:adds optional IF NOT EXISTS to ADD COLUMN [#6050](https://github.com/sqlfluff/sqlfluff/pull/6050) [@hawle](https://github.com/hawle)
* Replace types-pkg-resources with types-setuptools [#6039](https://github.com/sqlfluff/sqlfluff/pull/6039) [@keraion](https://github.com/keraion)
* Remove old deps for dbt templater [#6028](https://github.com/sqlfluff/sqlfluff/pull/6028) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Added GENERATED AS IDENTITY support to DataBricks dialect [#6004](https://github.com/sqlfluff/sqlfluff/pull/6004) [@nicolb2305](https://github.com/nicolb2305)
* Add support for Clickhouse ORDER BY WITH FILL [#6018](https://github.com/sqlfluff/sqlfluff/pull/6018) [@snikch](https://github.com/snikch)
* Parse API example [#6021](https://github.com/sqlfluff/sqlfluff/pull/6021) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add additional dateparts from DATEPART() [#6012](https://github.com/sqlfluff/sqlfluff/pull/6012) [@yorickbouma](https://github.com/yorickbouma)
* MariaDB: Add support for GROUP BY ... ASC/DESC and GROUP BY ... WITH ROLLUP [#6009](https://github.com/sqlfluff/sqlfluff/pull/6009) [@pprkut](https://github.com/pprkut)
* AM07: Handle set expressions with bracketed selects [#6005](https://github.com/sqlfluff/sqlfluff/pull/6005) [@keraion](https://github.com/keraion)
* MariaDB: Add support for DELETE/INSERT/REPLACE ... RETURNING [#6008](https://github.com/sqlfluff/sqlfluff/pull/6008) [@pprkut](https://github.com/pprkut)
* MariaDB: Add mariadb specific syntax for generated columns [#6007](https://github.com/sqlfluff/sqlfluff/pull/6007) [@pprkut](https://github.com/pprkut)
* Snowflake: fixes drop column if exists parsing rules [#5999](https://github.com/sqlfluff/sqlfluff/pull/5999) [@hawle](https://github.com/hawle)
* Fix TSQL Post Table Expr intrepreted as function [#6001](https://github.com/sqlfluff/sqlfluff/pull/6001) [@ulixius9](https://github.com/ulixius9)


## New Contributors
* [@yorickbouma](https://github.com/yorickbouma) made their first contribution in [#6012](https://github.com/sqlfluff/sqlfluff/pull/6012)
* [@snikch](https://github.com/snikch) made their first contribution in [#6018](https://github.com/sqlfluff/sqlfluff/pull/6018)
* [@nicolb2305](https://github.com/nicolb2305) made their first contribution in [#6004](https://github.com/sqlfluff/sqlfluff/pull/6004)
* [@alesbukovsky](https://github.com/alesbukovsky) made their first contribution in [#6010](https://github.com/sqlfluff/sqlfluff/pull/6010)
* [@rafalbog](https://github.com/rafalbog) made their first contribution in [#6025](https://github.com/sqlfluff/sqlfluff/pull/6025)
* [@jverhoeks](https://github.com/jverhoeks) made their first contribution in [#5399](https://github.com/sqlfluff/sqlfluff/pull/5399)
* [@moh-lch](https://github.com/moh-lch) made their first contribution in [#5480](https://github.com/sqlfluff/sqlfluff/pull/5480)
* [@Starstruckk](https://github.com/Starstruckk) made their first contribution in [#5727](https://github.com/sqlfluff/sqlfluff/pull/5727)
* [@culpgrant](https://github.com/culpgrant) made their first contribution in [#6031](https://github.com/sqlfluff/sqlfluff/pull/6031)
* [@urosstan-db](https://github.com/urosstan-db) made their first contribution in [#6054](https://github.com/sqlfluff/sqlfluff/pull/6054)
* [@ogirardot](https://github.com/ogirardot) made their first contribution in [#6060](https://github.com/sqlfluff/sqlfluff/pull/6060)
* [@D-to-the-K](https://github.com/D-to-the-K) made their first contribution in [#6082](https://github.com/sqlfluff/sqlfluff/pull/6082)
* [@bonisb](https://github.com/bonisb) made their first contribution in [#6085](https://github.com/sqlfluff/sqlfluff/pull/6085)
* [@gone](https://github.com/gone) made their first contribution in [#6077](https://github.com/sqlfluff/sqlfluff/pull/6077)
* [@YungChunLu](https://github.com/YungChunLu) made their first contribution in [#6059](https://github.com/sqlfluff/sqlfluff/pull/6059)

## [3.1.0] - 2024-07-03

## Highlights

This minor release has two breaking changes:
 - The addition of camelCase in the extended capitalisation policy. This change removes the ability to
autodetect PascalCase, from now on PascalCase, and camelCase must be explicitly set in the config if desired.
 - The detection method for sqlfluff config has changed. It should now be more consistent, regardless of how deep if the directory
structure you run the command from.

This release also brings in support for the MariaDB dialect. As well as this, there are many bugfixes,
and dialect improvements.

Thanks also to the **twelve** new contributors whose work was included
in this release! 🎉🎉🏆🎉🎉

## What’s Changed

* Snowflake: alter procedure & function updates [#5997](https://github.com/sqlfluff/sqlfluff/pull/5997) [@hawle](https://github.com/hawle)
* Snowflake: fix connect by prior selects [#5996](https://github.com/sqlfluff/sqlfluff/pull/5996) [@hawle](https://github.com/hawle)
* Snowflake: adds EVENT TABLE support [#5995](https://github.com/sqlfluff/sqlfluff/pull/5995) [@hawle](https://github.com/hawle)
* Feature/MariaDB dialect [#5856](https://github.com/sqlfluff/sqlfluff/pull/5856) [@Xemptuous](https://github.com/Xemptuous)
* Postgres: Fix multiline concat for special literals [#5965](https://github.com/sqlfluff/sqlfluff/pull/5965) [@keraion](https://github.com/keraion)
* ST05: Evaluate nested queries as a whole [#5990](https://github.com/sqlfluff/sqlfluff/pull/5990) [@keraion](https://github.com/keraion)
* Naïve multi-variant jinja linting [#5822](https://github.com/sqlfluff/sqlfluff/pull/5822) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Update Snowflake Unpivot Dialect to INCLUDE/EXCLUDE NULLs [#5961](https://github.com/sqlfluff/sqlfluff/pull/5961) [@danatmercury](https://github.com/danatmercury)
* Snowflake: Adds parsing fixes for external access integrations in create procedure and function [#5986](https://github.com/sqlfluff/sqlfluff/pull/5986) [@hawle](https://github.com/hawle)
* Select Analysis: Don't recursively crawl merge subselects [#5981](https://github.com/sqlfluff/sqlfluff/pull/5981) [@keraion](https://github.com/keraion)
* Parent dir config search [#5958](https://github.com/sqlfluff/sqlfluff/pull/5958) [@j-svensmark](https://github.com/j-svensmark)
* Enable AM02 for bigquery, clickhouse, databricks, db2 [#5979](https://github.com/sqlfluff/sqlfluff/pull/5979) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Add COMMENT ON support to Trino dialect [#5984](https://github.com/sqlfluff/sqlfluff/pull/5984) [@tunetheweb](https://github.com/tunetheweb)
* Snowflake: fix scriptless stored procedure parsing [#5982](https://github.com/sqlfluff/sqlfluff/pull/5982) [@hawle](https://github.com/hawle)
* Add support for custom JinjaTracer implementations [#5937](https://github.com/sqlfluff/sqlfluff/pull/5937) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* MySQL: Fix variable handlings inside expressions [#5967](https://github.com/sqlfluff/sqlfluff/pull/5967) [@kzosabe](https://github.com/kzosabe)
* Allow anonymous PIVOTs in Databricks [#5968](https://github.com/sqlfluff/sqlfluff/pull/5968) [@TheCleric](https://github.com/TheCleric)
* Rebreak: Fix meta dedent segment order [#5972](https://github.com/sqlfluff/sqlfluff/pull/5972) [@keraion](https://github.com/keraion)
* Update athena dialect for CTAS [#5974](https://github.com/sqlfluff/sqlfluff/pull/5974) [@KulykDmytro](https://github.com/KulykDmytro)
* fix(dialect-trino): Support Grouping Sets [#5970](https://github.com/sqlfluff/sqlfluff/pull/5970) [@eskabetxe](https://github.com/eskabetxe)
* BigQuery: Support various DROP statements [#5966](https://github.com/sqlfluff/sqlfluff/pull/5966) [@kzosabe](https://github.com/kzosabe)
* AL07: Fix self-referencing table aliases [#5963](https://github.com/sqlfluff/sqlfluff/pull/5963) [@keraion](https://github.com/keraion)
* Clickhouse 'create view' support [#5910](https://github.com/sqlfluff/sqlfluff/pull/5910) [@DimaSamodurov](https://github.com/DimaSamodurov)
* Capitalisation: Add camelCase [#5777](https://github.com/sqlfluff/sqlfluff/pull/5777) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Exasol: Use ANSI value_clause to handle insert_stmts correctly [#5959](https://github.com/sqlfluff/sqlfluff/pull/5959) [@stephnan](https://github.com/stephnan)
* Support quoted psql parameters with `placeholder` templater [#5880](https://github.com/sqlfluff/sqlfluff/pull/5880) [@fvankrieken](https://github.com/fvankrieken)
* Don't indent invisible template slices [#5938](https://github.com/sqlfluff/sqlfluff/pull/5938) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* 5944: Add support for databricks named parameters [#5946](https://github.com/sqlfluff/sqlfluff/pull/5946) [@TheCleric](https://github.com/TheCleric)
* Add support for Databricks TRACK HISTORY [#5948](https://github.com/sqlfluff/sqlfluff/pull/5948) [@TheCleric](https://github.com/TheCleric)
* BigQuery: Support various ALTER statements [#5943](https://github.com/sqlfluff/sqlfluff/pull/5943) [@kzosabe](https://github.com/kzosabe)
* ClickHouse query-level SETTINGS support [#5941](https://github.com/sqlfluff/sqlfluff/pull/5941) [@pheepa](https://github.com/pheepa)
* MySQL: Add support for generated columns [#5939](https://github.com/sqlfluff/sqlfluff/pull/5939) [@pprkut](https://github.com/pprkut)
* Exasol: add REGEXP_LIKE [#5936](https://github.com/sqlfluff/sqlfluff/pull/5936) [@stephnan](https://github.com/stephnan)
* SQLite: Over clause support for window functions [#5935](https://github.com/sqlfluff/sqlfluff/pull/5935) [@atishay](https://github.com/atishay)
* T-SQL: Parameter assignment in SELECT vs alias [#5934](https://github.com/sqlfluff/sqlfluff/pull/5934) [@drjwelch](https://github.com/drjwelch)
* SQLite: Add named parameters support [#5914](https://github.com/sqlfluff/sqlfluff/pull/5914) [@atishay](https://github.com/atishay)
* SQLite: Support with key as a column name (as needed by json_each) [#5918](https://github.com/sqlfluff/sqlfluff/pull/5918) [@atishay](https://github.com/atishay)
* Add loader_search_path setting to Jinja templater [#5930](https://github.com/sqlfluff/sqlfluff/pull/5930) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* SQLite: Add support for JSON functions. Fixes #5896 [#5917](https://github.com/sqlfluff/sqlfluff/pull/5917) [@atishay](https://github.com/atishay)
* dbt Templater: Suppress dbt 1.8 log messages [#5907](https://github.com/sqlfluff/sqlfluff/pull/5907) [@keraion](https://github.com/keraion)
* Clarify docs around subdir handling when loading macros [#5924](https://github.com/sqlfluff/sqlfluff/pull/5924) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* fix: add missing comma in Snowflake file types list [#5923](https://github.com/sqlfluff/sqlfluff/pull/5923) [@gvozdvmozgu](https://github.com/gvozdvmozgu)
* SQLite: Specialize create view with support for temporary views. [#5919](https://github.com/sqlfluff/sqlfluff/pull/5919) [@atishay](https://github.com/atishay)
* BigQuery: Fix array type parsing [#5912](https://github.com/sqlfluff/sqlfluff/pull/5912) [@kzosabe](https://github.com/kzosabe)
* BigQuery: Support unimplemented alter table and view statements [#5911](https://github.com/sqlfluff/sqlfluff/pull/5911) [@kzosabe](https://github.com/kzosabe)

## New Contributors

* [@atishay](https://github.com/atishay) made their first contribution in [#5919](https://github.com/sqlfluff/sqlfluff/pull/5919)
* [@drjwelch](https://github.com/drjwelch) made their first contribution in [#5934](https://github.com/sqlfluff/sqlfluff/pull/5934)
* [@stephnan](https://github.com/stephnan) made their first contribution in [#5936](https://github.com/sqlfluff/sqlfluff/pull/5936)
* [@pprkut](https://github.com/pprkut) made their first contribution in [#5939](https://github.com/sqlfluff/sqlfluff/pull/5939)
* [@pheepa](https://github.com/pheepa) made their first contribution in [#5941](https://github.com/sqlfluff/sqlfluff/pull/5941)
* [@TheCleric](https://github.com/TheCleric) made their first contribution in [#5948](https://github.com/sqlfluff/sqlfluff/pull/5948)
* [@fvankrieken](https://github.com/fvankrieken) made their first contribution in [#5880](https://github.com/sqlfluff/sqlfluff/pull/5880)
* [@DimaSamodurov](https://github.com/DimaSamodurov) made their first contribution in [#5910](https://github.com/sqlfluff/sqlfluff/pull/5910)
* [@eskabetxe](https://github.com/eskabetxe) made their first contribution in [#5970](https://github.com/sqlfluff/sqlfluff/pull/5970)
* [@hawle](https://github.com/hawle) made their first contribution in [#5982](https://github.com/sqlfluff/sqlfluff/pull/5982)
* [@danatmercury](https://github.com/danatmercury) made their first contribution in [#5961](https://github.com/sqlfluff/sqlfluff/pull/5961)
* [@Xemptuous](https://github.com/Xemptuous) made their first contribution in [#5856](https://github.com/sqlfluff/sqlfluff/pull/5856)

## [3.0.7] - 2024-05-23

## Highlights

This is primarily a fix for compatibility with dbt 1.8+. Beyond
that it also brings several dialect improvements to SQLite, Bigquery,
MySQL, Oracle & Clickhouse.

Thanks also to the **five** new contributors whose work was included
in this release! 🎉🎉🏆🎉🎉

## What’s Changed

* Add more minor features and fixes to sqlite dialect [#5894](https://github.com/sqlfluff/sqlfluff/pull/5894) [@Enduriel](https://github.com/Enduriel)
* Fix Clickhouse identifiers format [#5890](https://github.com/sqlfluff/sqlfluff/pull/5890) [@Pavel-Strybuk](https://github.com/Pavel-Strybuk)
* Add full support for on conflict clause in SQLite [#5888](https://github.com/sqlfluff/sqlfluff/pull/5888) [@Enduriel](https://github.com/Enduriel)
* dbt Templater Plugin: dbt 1.8 support [#5892](https://github.com/sqlfluff/sqlfluff/pull/5892) [@keraion](https://github.com/keraion)
* Added support for oracle materialized view [#5883](https://github.com/sqlfluff/sqlfluff/pull/5883) [@harshsoni2024](https://github.com/harshsoni2024)
* BigQuery: Support ALTER TABLE ADD KEY statements [#5881](https://github.com/sqlfluff/sqlfluff/pull/5881) [@kzosabe](https://github.com/kzosabe)
* MySQL: Support DIV and MOD operators [#5879](https://github.com/sqlfluff/sqlfluff/pull/5879) [@kzosabe](https://github.com/kzosabe)
* Update documentation to include all templaters [#5873](https://github.com/sqlfluff/sqlfluff/pull/5873) [@timchurch](https://github.com/timchurch)
* MySQL: Define date part function names [#5874](https://github.com/sqlfluff/sqlfluff/pull/5874) [@kzosabe](https://github.com/kzosabe)
* Remove typing_extensions requirement [#5860](https://github.com/sqlfluff/sqlfluff/pull/5860) [@qarkai](https://github.com/qarkai)
* BigQuery: Fix EXPORT DATA statement [#5859](https://github.com/sqlfluff/sqlfluff/pull/5859) [@kzosabe](https://github.com/kzosabe)
* BigQuery: Support CREATE INDEX statements [#5858](https://github.com/sqlfluff/sqlfluff/pull/5858) [@kzosabe](https://github.com/kzosabe)

## New Contributors

* [@qarkai](https://github.com/qarkai) made their first contribution in [#5860](https://github.com/sqlfluff/sqlfluff/pull/5860)
* [@timchurch](https://github.com/timchurch) made their first contribution in [#5873](https://github.com/sqlfluff/sqlfluff/pull/5873)
* [@harshsoni2024](https://github.com/harshsoni2024) made their first contribution in [#5883](https://github.com/sqlfluff/sqlfluff/pull/5883)
* [@Enduriel](https://github.com/Enduriel) made their first contribution in [#5888](https://github.com/sqlfluff/sqlfluff/pull/5888)
* [@Pavel-Strybuk](https://github.com/Pavel-Strybuk) made their first contribution in [#5890](https://github.com/sqlfluff/sqlfluff/pull/5890)

## [3.0.6] - 2024-05-06

## Highlights

This release primarily fixes an issue introduced by the recent dbt 1.7.14 release,
and better support for dbt 1.7+. It also includes a range of dialect improvements
and CLI refinements.

This release also includes the groundwork for linting the unrendered sections of
Jinja templates. More documentation on this will be released in due course when
it's ready for beta testing.

Thanks also to [@padraic00](https://github.com/padraic00) &
[@burhanyasar](https://github.com/burhanyasar) who made their first contributions
in this release. 🎉🎉🏆🎉🎉

## What’s Changed

* [fix_clickhouse] Temporary Table Create AS SELECT [#5843](https://github.com/sqlfluff/sqlfluff/pull/5843) [@konnectr](https://github.com/konnectr)
* Bugfix: ST02 - Compare entire condition expression [#5850](https://github.com/sqlfluff/sqlfluff/pull/5850) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Clichouse prewhere [#5849](https://github.com/sqlfluff/sqlfluff/pull/5849) [@konnectr](https://github.com/konnectr)
* BigQuery: Support missing DROP statements [#5848](https://github.com/sqlfluff/sqlfluff/pull/5848) [@kzosabe](https://github.com/kzosabe)
* BigQuery: various CREATE statements [#5846](https://github.com/sqlfluff/sqlfluff/pull/5846) [@greg-finley](https://github.com/greg-finley)
* BigQuery Alter Schema [#5835](https://github.com/sqlfluff/sqlfluff/pull/5835) [@greg-finley](https://github.com/greg-finley)
* Snowflake execute immediate from [#5836](https://github.com/sqlfluff/sqlfluff/pull/5836) [@greg-finley](https://github.com/greg-finley)
* Support dbt 1.7 [#5842](https://github.com/sqlfluff/sqlfluff/pull/5842) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: Create extension cascade [#5834](https://github.com/sqlfluff/sqlfluff/pull/5834) [@greg-finley](https://github.com/greg-finley)
* Postgres: Add Support for PostGIS operators [#5830](https://github.com/sqlfluff/sqlfluff/pull/5830) [@burhanyasar](https://github.com/burhanyasar)
* Db2: Support additional CREATE INDEX options [#5827](https://github.com/sqlfluff/sqlfluff/pull/5827) [@keraion](https://github.com/keraion)
* Allow to align all siblings when respacing [#5826](https://github.com/sqlfluff/sqlfluff/pull/5826) [@borchero](https://github.com/borchero)
* BigQuery: Support EXECUTE IMMEDIATE [#5820](https://github.com/sqlfluff/sqlfluff/pull/5820) [@keraion](https://github.com/keraion)
* BigQuery: Support CREATE ROW ACCESS POLICY statement [#5821](https://github.com/sqlfluff/sqlfluff/pull/5821) [@kzosabe](https://github.com/kzosabe)
* Fix Jinja variant location correction [#5814](https://github.com/sqlfluff/sqlfluff/pull/5814) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Test cases for linter fails. [#5815](https://github.com/sqlfluff/sqlfluff/pull/5815) [@alanmcruickshank](https://github.com/alanmcruickshank)
* BigQuery: Support nested BEGIN, Fix CREATE PROCEDURE OPTIONS [#5816](https://github.com/sqlfluff/sqlfluff/pull/5816) [@keraion](https://github.com/keraion)
* Bring multiple jinja variants through to the parser. [#5794](https://github.com/sqlfluff/sqlfluff/pull/5794) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix placeholder labelling [#5813](https://github.com/sqlfluff/sqlfluff/pull/5813) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Tighten up the return from .process() [#5810](https://github.com/sqlfluff/sqlfluff/pull/5810) [@alanmcruickshank](https://github.com/alanmcruickshank)
* BigQuery: Support CREATE MATERIALIZED VIEW AS REPLICA OF [#5811](https://github.com/sqlfluff/sqlfluff/pull/5811) [@kzosabe](https://github.com/kzosabe)
* BigQuery: Support OPTIONS in CREATE FUNCTION statement [#5812](https://github.com/sqlfluff/sqlfluff/pull/5812) [@kzosabe](https://github.com/kzosabe)
* TSQL: fix `ALTER TABLE ... SWITCH PARTITION` [#5807](https://github.com/sqlfluff/sqlfluff/pull/5807) [@keen85](https://github.com/keen85)
* SparkSQL: Add functions that use UNIT keywords [#5806](https://github.com/sqlfluff/sqlfluff/pull/5806) [@keraion](https://github.com/keraion)
* CLI: Add `--stdin-filename` option [#5805](https://github.com/sqlfluff/sqlfluff/pull/5805) [@keraion](https://github.com/keraion)
* TSQL: parse `CREATE/ALTER/DROP MASTER KEY` [#5802](https://github.com/sqlfluff/sqlfluff/pull/5802) [@keen85](https://github.com/keen85)
* Jinja Variant Configuration [#5785](https://github.com/sqlfluff/sqlfluff/pull/5785) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Small refactor in jinja templater [#5786](https://github.com/sqlfluff/sqlfluff/pull/5786) [@alanmcruickshank](https://github.com/alanmcruickshank)
* BigQuery: Support FOR SYSTEM_TIME AS OF in CREATE TABLE CLONE statement [#5798](https://github.com/sqlfluff/sqlfluff/pull/5798) [@kzosabe](https://github.com/kzosabe)
* TSQL: support for `CREATE/ALTER PARTITION FUNCTION/SCHEME` [#5793](https://github.com/sqlfluff/sqlfluff/pull/5793) [@keen85](https://github.com/keen85)
* BigQuery: Support DEFAULT COLLATE segment [#5790](https://github.com/sqlfluff/sqlfluff/pull/5790) [@kzosabe](https://github.com/kzosabe)
* TSQL: support computed columns [#5792](https://github.com/sqlfluff/sqlfluff/pull/5792) [@keen85](https://github.com/keen85)
* Simplify one of the lexer methods [#5788](https://github.com/sqlfluff/sqlfluff/pull/5788) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Improve light colour highlight [#5784](https://github.com/sqlfluff/sqlfluff/pull/5784) [@alanmcruickshank](https://github.com/alanmcruickshank)
* SparkSQL: Support TIMESTAMP_LTZ and TIMESTAMP_NTZ types [#5783](https://github.com/sqlfluff/sqlfluff/pull/5783) [@padraic00](https://github.com/padraic00)

## New Contributors

* [@padraic00](https://github.com/padraic00) made their first contribution in [#5783](https://github.com/sqlfluff/sqlfluff/pull/5783)
* [@burhanyasar](https://github.com/burhanyasar) made their first contribution in [#5830](https://github.com/sqlfluff/sqlfluff/pull/5830)

## [3.0.5] - 2024-04-19

## Highlights

This release contains one larger change, which is a big upgrade to case sensitivity in
the alias use rules. Also allowing the customisation of how SQLFluff uses case sensitivity
in rules like AL05. Beyond that, this also includes a handful of dialect improvements.

Thanks especially to [@olshak](https://github.com/olshak), [@MarkPaulin](https://github.com/MarkPaulin),
[@mhoogendoorn](https://github.com/mhoogendoorn) & [@kawashiro](https://github.com/kawashiro)
who made their first contributions in this release! 🚀

## What’s Changed

* BigQuery: Support CREATE SNAPSHOT TABLE statement [#5779](https://github.com/sqlfluff/sqlfluff/pull/5779) [@kzosabe](https://github.com/kzosabe)
* Upgrades to release actions. [#5774](https://github.com/sqlfluff/sqlfluff/pull/5774) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Improve Snowflake syntax support [#5770](https://github.com/sqlfluff/sqlfluff/pull/5770) [@kawashiro](https://github.com/kawashiro)
* TSQL: allow 'OR ALTER' on 'CREATE TRIGGER' [#5772](https://github.com/sqlfluff/sqlfluff/pull/5772) [@mhoogendoorn](https://github.com/mhoogendoorn)
* Enhancement: Improved Identifiers - casefolding, quoted values, and basic escaping [#5726](https://github.com/sqlfluff/sqlfluff/pull/5726) [@keraion](https://github.com/keraion)
* TSQL: Fix bare functions in default constraints [#5771](https://github.com/sqlfluff/sqlfluff/pull/5771) [@MarkPaulin](https://github.com/MarkPaulin)
* MySQL: Fix parsing 'ALTER TABLE ts ADD COLUMN modified_at TIMESTAMP NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP;' (#5766) [#5767](https://github.com/sqlfluff/sqlfluff/pull/5767) [@olshak](https://github.com/olshak)


## New Contributors
* [@olshak](https://github.com/olshak) made their first contribution in [#5767](https://github.com/sqlfluff/sqlfluff/pull/5767)
* [@MarkPaulin](https://github.com/MarkPaulin) made their first contribution in [#5771](https://github.com/sqlfluff/sqlfluff/pull/5771)
* [@mhoogendoorn](https://github.com/mhoogendoorn) made their first contribution in [#5772](https://github.com/sqlfluff/sqlfluff/pull/5772)
* [@kawashiro](https://github.com/kawashiro) made their first contribution in [#5770](https://github.com/sqlfluff/sqlfluff/pull/5770)

## [3.0.4] - 2024-04-07

## Highlights

This is a standard bugfix release bringing a bunch of dialect improvements and
bugfixes. Almost every dialect sees some improvements and it also includes
quality of life improvements to the CLI, pre-commit hooks, docs and several
rules.

Thanks also to the **eight** new contributors whose first contributions are
included in this release. 🎉🎉🏆🎉🎉

## What’s Changed

* TSQL: Move PROPERTY to unreserved [#5759](https://github.com/sqlfluff/sqlfluff/pull/5759) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Mysql: Add Character Set Literals [#5755](https://github.com/sqlfluff/sqlfluff/pull/5755) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Snowflake: Support ASOF Joins [#5756](https://github.com/sqlfluff/sqlfluff/pull/5756) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Mysql: Support scoped function calls [#5757](https://github.com/sqlfluff/sqlfluff/pull/5757) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: Support pgvector vector type [#5758](https://github.com/sqlfluff/sqlfluff/pull/5758) [@WittierDinosaur](https://github.com/WittierDinosaur)
* SQLite: Support RETURNING Clause [#5760](https://github.com/sqlfluff/sqlfluff/pull/5760) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: Allow return control structures in atomic functions [#5761](https://github.com/sqlfluff/sqlfluff/pull/5761) [@WittierDinosaur](https://github.com/WittierDinosaur)
* ST04: Retain comments when flattening `CASE` [#5753](https://github.com/sqlfluff/sqlfluff/pull/5753) [@keraion](https://github.com/keraion)
* dbt templater: Raise UserError when using stdin [#5752](https://github.com/sqlfluff/sqlfluff/pull/5752) [@keraion](https://github.com/keraion)
* SQLite: Add `GLOB`, `MATCH`. Improved `REGEXP` [#5745](https://github.com/sqlfluff/sqlfluff/pull/5745) [@keraion](https://github.com/keraion)
* Databricks: Fix Aliases for Join-like objects [#5748](https://github.com/sqlfluff/sqlfluff/pull/5748) [@keraion](https://github.com/keraion)
* Add missing README ref, and issues labels [#5741](https://github.com/sqlfluff/sqlfluff/pull/5741) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Qual: Add pre-commit to CI [#5730](https://github.com/sqlfluff/sqlfluff/pull/5730) [@mdeweerd](https://github.com/mdeweerd)
* Added support for 'greater/less than or equal' on ANSI CASE statement [#5728](https://github.com/sqlfluff/sqlfluff/pull/5728) [@IliyanKostov9](https://github.com/IliyanKostov9)
* Remove `--force` flag from pre-commit hook definition [#5739](https://github.com/sqlfluff/sqlfluff/pull/5739) [@borchero](https://github.com/borchero)
* adding snake_case to CP01 extended_capitalisation_policy [#5736](https://github.com/sqlfluff/sqlfluff/pull/5736) [@alecsgonz](https://github.com/alecsgonz)
* ST04: Ignore simplifying `CASE`s with different expressions [#5735](https://github.com/sqlfluff/sqlfluff/pull/5735) [@keraion](https://github.com/keraion)
* Fix #5724 mysql: Allow Line comments without space after -- [#5731](https://github.com/sqlfluff/sqlfluff/pull/5731) [@mdeweerd](https://github.com/mdeweerd)
* Fix spelling [#5729](https://github.com/sqlfluff/sqlfluff/pull/5729) [@mdeweerd](https://github.com/mdeweerd)
* Fix implementation for view_column_name_list in BigQuery's CREATE VIEW [#5738](https://github.com/sqlfluff/sqlfluff/pull/5738) [@kzosabe](https://github.com/kzosabe)
* CLI: Suppress tracebacks on render/fix/format [#5734](https://github.com/sqlfluff/sqlfluff/pull/5734) [@keraion](https://github.com/keraion)
* Clickhouse: add parsing for select except clause [#5725](https://github.com/sqlfluff/sqlfluff/pull/5725) [@tojahech](https://github.com/tojahech)
* Add array type support to Trino dialect [#5722](https://github.com/sqlfluff/sqlfluff/pull/5722) [@kirkhansen](https://github.com/kirkhansen)
* Fix/snowflake unparsable tag in create stmt [#5720](https://github.com/sqlfluff/sqlfluff/pull/5720) [@mariq41](https://github.com/mariq41)
* Fix/snowflake ext storage [#5714](https://github.com/sqlfluff/sqlfluff/pull/5714) [@mariq41](https://github.com/mariq41)
* Clickhouse: add parsing for "distinct on" syntax [#5716](https://github.com/sqlfluff/sqlfluff/pull/5716) [@tojahech](https://github.com/tojahech)
* added refresh mode init on create table statement [#5715](https://github.com/sqlfluff/sqlfluff/pull/5715) [@IliyanKostov9](https://github.com/IliyanKostov9)
* added `ifNotExistsGrammar` to Snowflake procedure [#5709](https://github.com/sqlfluff/sqlfluff/pull/5709) [@IliyanKostov9](https://github.com/IliyanKostov9)
* Trino: 'TIMESTAMP(p)' no longer triggers LT01 [#5711](https://github.com/sqlfluff/sqlfluff/pull/5711) [@rileymcdowell](https://github.com/rileymcdowell)
* Snowflake: add support for streamlit [#5692](https://github.com/sqlfluff/sqlfluff/pull/5692) [@vgw-chriskruger](https://github.com/vgw-chriskruger)

## New Contributors

* [@vgw-chriskruger](https://github.com/vgw-chriskruger) made their first contribution in [#5692](https://github.com/sqlfluff/sqlfluff/pull/5692)
* [@IliyanKostov9](https://github.com/IliyanKostov9) made their first contribution in [#5709](https://github.com/sqlfluff/sqlfluff/pull/5709)
* [@tojahech](https://github.com/tojahech) made their first contribution in [#5716](https://github.com/sqlfluff/sqlfluff/pull/5716)
* [@mariq41](https://github.com/mariq41) made their first contribution in [#5714](https://github.com/sqlfluff/sqlfluff/pull/5714)
* [@kirkhansen](https://github.com/kirkhansen) made their first contribution in [#5722](https://github.com/sqlfluff/sqlfluff/pull/5722)
* [@kzosabe](https://github.com/kzosabe) made their first contribution in [#5738](https://github.com/sqlfluff/sqlfluff/pull/5738)
* [@mdeweerd](https://github.com/mdeweerd) made their first contribution in [#5729](https://github.com/sqlfluff/sqlfluff/pull/5729)
* [@alecsgonz](https://github.com/alecsgonz) made their first contribution in [#5736](https://github.com/sqlfluff/sqlfluff/pull/5736)

## [3.0.3] - 2024-03-22

## Highlights

This is a standard minor release fixing a set of dialect issues with Trino, BigQuery,
Vertica and Snowflake.

Thanks to [@maegan-canva](https://github.com/maegan-canva),
[@rileymcdowell](https://github.com/rileymcdowell) &
[@paysni](https://github.com/paysni) who made their first contributions in this release.

## What’s Changed

* [TSQL] Create columnstore indexes [#5708](https://github.com/sqlfluff/sqlfluff/pull/5708) [@paysni](https://github.com/paysni)
* [Vertica] fix gaps for some datatypes, complex alias support, fix group by for DDL [#5691](https://github.com/sqlfluff/sqlfluff/pull/5691) [@PolitePp](https://github.com/PolitePp)
* BigQuery: Unreserve KEY keyword [#5703](https://github.com/sqlfluff/sqlfluff/pull/5703) [@greg-finley](https://github.com/greg-finley)
* Trino: Add INTEGER synonym of INT [#5702](https://github.com/sqlfluff/sqlfluff/pull/5702) [@rileymcdowell](https://github.com/rileymcdowell)
* Snowflake shouldn't reserve DO as a keyword. [#5699](https://github.com/sqlfluff/sqlfluff/pull/5699) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Allow use of STREAM in snowflake CHANGES clause [#5698](https://github.com/sqlfluff/sqlfluff/pull/5698) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Trino: Parse regexp_replace with lambda func [#5683](https://github.com/sqlfluff/sqlfluff/pull/5683) [@rileymcdowell](https://github.com/rileymcdowell)
* Documentation update: Remove reference to alias' default config being "consistent" [#5689](https://github.com/sqlfluff/sqlfluff/pull/5689) [@maegan-canva](https://github.com/maegan-canva)

## New Contributors
* [@maegan-canva](https://github.com/maegan-canva) made their first contribution in [#5689](https://github.com/sqlfluff/sqlfluff/pull/5689)
* [@rileymcdowell](https://github.com/rileymcdowell) made their first contribution in [#5683](https://github.com/sqlfluff/sqlfluff/pull/5683)
* [@paysni](https://github.com/paysni) made their first contribution in [#5708](https://github.com/sqlfluff/sqlfluff/pull/5708)

## [3.0.2] - 2024-03-17

## Highlights

This is primarily another hotfix release for 3.0.0. Specifically making sure the
deprecation warnings for `-f/--force` go to `stderr` rather than `stdout`. It also
includes two dialect improvements, one for Snowflake and one for T-SQL.

## What’s Changed

* Snowflake: Support External Volumes [#5684](https://github.com/sqlfluff/sqlfluff/pull/5684) [@WittierDinosaur](https://github.com/WittierDinosaur)
* T-SQL: Support Reconfigure [#5685](https://github.com/sqlfluff/sqlfluff/pull/5685) [@WittierDinosaur](https://github.com/WittierDinosaur)
* CLI: Make `--force` deprecation print on stderr [#5681](https://github.com/sqlfluff/sqlfluff/pull/5681) [@keraion](https://github.com/keraion)

## [3.0.1] - 2024-03-13

## Highlights

This minor release is a hotfix to resolve a bug introduced affecting CLI exit codes
in the 3.0.0 release.

## What’s Changed

* Fix 5673 [#5676](https://github.com/sqlfluff/sqlfluff/pull/5676) [@alanmcruickshank](https://github.com/alanmcruickshank)

## [3.0.0] - 2024-03-12

## Highlights

This release brings several breaking changes to previous releases. Most notably:

* It drops support for python 3.7, which reached end of life in June 2023.

* It migrates to `pyproject.toml` rather than `setup.cfg` as the python
  packaging configuration file (although keeping `setuptools` as the default backend).

* The serialised output for `sqlfluff lint` (and the corresponding API methods)
  now contains more information about the span of linting issues, initial
  proposed fixes and several statistics which were previously only accessible via
  csv export. Beside the *new* fields, the original fields of `line_pos` and
  `line_no` have been renamed to `start_line_pos` and `start_line_no`, to
  distinguish them from the new fields starting `end_*`.

* The default `annotation_level` set by the `--annotation-level`
  option on the `sqlfluff lint` command has been changed from `notice`
  to `warning`, to better distinguish linting errors from warnings, which
  always now have the level of `notice`. This is only relevant when using
  the `github-annotation` or `github-annotation-native` formats.

* A change in the default behaviour for `convention.not_equals`. The new default
  is to be `consistent`, which is slightly more relaxed than the original
  behaviour.

* The `--force` option has been deprecated on `sqlfluff fix` as that option is
  now the default behaviour. This is to enable significant reductions in memory
  overhead when linting large projects.

* The long since deprecated `--disable_progress_bar` option has been removed
  (which was replaced by the kabab-case `--disable-progress-bar` more than a
  year ago).

* Plugins are now loaded progressively, and with error handling. If a plugin
  fails to load, SQLFluff will now continue onward and try to run regardless
  while also showing a more helpful error message.

On top of these changes, there have a been a whole host of dialect improvements
and additions, in particular the inclusion of a`vertica` dialect for the
first time. There's also:

* A new rule (`aliasing.self_alias.column`) which prevents aliasing a column as itself.

* A change to disables AL01 (`aliasing.table`) by default for Oracle.

* A change to allow AL05 to allow aliasing for a `VALUES` clause.

For more specifics please take a look at the
[release notes](https://docs.sqlfluff.com/en/latest/releasenotes.html).

Thanks to the community for patience during the release cycle for 3.0.0, which
has taken a little longer than expected. Thanks also to the **TWENTY SEVEN** new
contributors whose changes are included in this release. 🎉🎉🏆🎉🎉

## What’s Changed

* Progressively load plugins [#5661](https://github.com/sqlfluff/sqlfluff/pull/5661) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Postgres: AL05, ignore aliases in values clause [#5669](https://github.com/sqlfluff/sqlfluff/pull/5669) [@keraion](https://github.com/keraion)
* Add Postgres CREATE FOREIGN TABLE statement [#5657](https://github.com/sqlfluff/sqlfluff/pull/5657) [@edpft](https://github.com/edpft)
* Lexer: Handle escaped curly brace slices from the python templater [#5666](https://github.com/sqlfluff/sqlfluff/pull/5666) [@keraion](https://github.com/keraion)
* [CI]: Update pre-commit hook versions [#5665](https://github.com/sqlfluff/sqlfluff/pull/5665) [@keraion](https://github.com/keraion)
* Resolves #5624: Snowflake unparsable unset table options [#5664](https://github.com/sqlfluff/sqlfluff/pull/5664) [@andychannery](https://github.com/andychannery)
* Revert Ruff Changes [#5662](https://github.com/sqlfluff/sqlfluff/pull/5662) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Complete the memory overhead work on cli fix [#5653](https://github.com/sqlfluff/sqlfluff/pull/5653) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Resolve #5647: Snowflake unparsable variant access after cast [#5658](https://github.com/sqlfluff/sqlfluff/pull/5658) [@andychannery](https://github.com/andychannery)
* BQ PK and FK [#5654](https://github.com/sqlfluff/sqlfluff/pull/5654) [@OTooleMichael](https://github.com/OTooleMichael)
* Prep version 3.0.0a6 [#5652](https://github.com/sqlfluff/sqlfluff/pull/5652) [@github-actions](https://github.com/github-actions)
* Add Support for Databricks `CREATE FUNCTION` Syntax in SparkSQL Parser [#5615](https://github.com/sqlfluff/sqlfluff/pull/5615) [@mitchellvanrijkom](https://github.com/mitchellvanrijkom)
* Swap fix `--force` for `--check` [#5650](https://github.com/sqlfluff/sqlfluff/pull/5650) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Remove `DeprecatedOption` [#5649](https://github.com/sqlfluff/sqlfluff/pull/5649) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Resolve broken loop limit test [#5651](https://github.com/sqlfluff/sqlfluff/pull/5651) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake: Move NOTIFY to non-reserved words [#5645](https://github.com/sqlfluff/sqlfluff/pull/5645) [@greg-finley](https://github.com/greg-finley)
* BigQuery: GROUP BY ALL [#5646](https://github.com/sqlfluff/sqlfluff/pull/5646) [@greg-finley](https://github.com/greg-finley)
* chore: use pre-calculated `_code_indices` in `BaseSegment::raw_segmen… [#5644](https://github.com/sqlfluff/sqlfluff/pull/5644) [@gvozdvmozgu](https://github.com/gvozdvmozgu)
* Fix Snowflake Semistructured identifier parsing regex-expression [#5635](https://github.com/sqlfluff/sqlfluff/pull/5635) [@DannyMor](https://github.com/DannyMor)
* Postgres: Update ReferentialActionGrammar to support sets of columns [#5628](https://github.com/sqlfluff/sqlfluff/pull/5628) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Snowflake: Add syntax for masking policy force [#5629](https://github.com/sqlfluff/sqlfluff/pull/5629) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: Allow nested block comments [#5630](https://github.com/sqlfluff/sqlfluff/pull/5630) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: Add Create, Alter, Drop Statistics [#5631](https://github.com/sqlfluff/sqlfluff/pull/5631) [@WittierDinosaur](https://github.com/WittierDinosaur)
* T-SQL Fix relative sql filepath lexer [#5632](https://github.com/sqlfluff/sqlfluff/pull/5632) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Tech Debt: Replace some sequences with their Ref equivalents [#5633](https://github.com/sqlfluff/sqlfluff/pull/5633) [@WittierDinosaur](https://github.com/WittierDinosaur)
* ANSI/MYSQL: Support Create Role If Not Exists [#5634](https://github.com/sqlfluff/sqlfluff/pull/5634) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Add Vertica dialect [#5640](https://github.com/sqlfluff/sqlfluff/pull/5640) [@PolitePp](https://github.com/PolitePp)
* Add Support for Snowflake Materialised View and Column Masking Policy [#5637](https://github.com/sqlfluff/sqlfluff/pull/5637) [@ulixius9](https://github.com/ulixius9)
* [snowflake dialect] support ALTER TABLE ... ADD COLUMN IF NOT EXISTS [#5621](https://github.com/sqlfluff/sqlfluff/pull/5621) [@gshen7](https://github.com/gshen7)
* SQLite: Make `DISTINCT FROM` optional; SQLite/TSQL/Exasol: Nothing'd `NanLiteralSegment` [#5620](https://github.com/sqlfluff/sqlfluff/pull/5620) [@keraion](https://github.com/keraion)
* Upgrade greenplum dialect [#5546](https://github.com/sqlfluff/sqlfluff/pull/5546) [@kkozhakin](https://github.com/kkozhakin)
* Oracle: parse length qualifier in types [#5613](https://github.com/sqlfluff/sqlfluff/pull/5613) [@Jefffrey](https://github.com/Jefffrey)
* Multiple Dialects: Fix handling of nested sets expressions [#5606](https://github.com/sqlfluff/sqlfluff/pull/5606) [@keraion](https://github.com/keraion)
* DB2: Add labeled durations and special registers [#5612](https://github.com/sqlfluff/sqlfluff/pull/5612) [@keraion](https://github.com/keraion)
* Sparksql: Fix `LATERAL VIEW` following `JOIN`; `CLUSTER|SORT|DISTRIBUTE BY` or `QUALIFY` without `FROM` [#5602](https://github.com/sqlfluff/sqlfluff/pull/5602) [@keraion](https://github.com/keraion)
* File helpers and config test parameterisation. [#5579](https://github.com/sqlfluff/sqlfluff/pull/5579) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Memory overhead optimisations during linting [#5585](https://github.com/sqlfluff/sqlfluff/pull/5585) [@alanmcruickshank](https://github.com/alanmcruickshank)
* fix: multiple columns foreign key constraint (#5592) [#5594](https://github.com/sqlfluff/sqlfluff/pull/5594) [@maoxingda](https://github.com/maoxingda)
* [CI] Add `no_implicit_reexport` mypy check [#5509](https://github.com/sqlfluff/sqlfluff/pull/5509) [@Koyaani](https://github.com/Koyaani)
* Prep version 3.0.0a5 [#5512](https://github.com/sqlfluff/sqlfluff/pull/5512) [@github-actions](https://github.com/github-actions)
* Add support & test for postgres alter policy with multiple clauses [#5577](https://github.com/sqlfluff/sqlfluff/pull/5577) [@fnimick](https://github.com/fnimick)
* Update github actions to latest versions [#5584](https://github.com/sqlfluff/sqlfluff/pull/5584) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Allows using dbt cross project ref in jinja templater [#5574](https://github.com/sqlfluff/sqlfluff/pull/5574) [@alangner](https://github.com/alangner)
* Improve support for Jinja templater plugins with custom tags [#5543](https://github.com/sqlfluff/sqlfluff/pull/5543) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* Databricks: fix `EXCEPT` with qualified column reference [#5557](https://github.com/sqlfluff/sqlfluff/pull/5557) [@keraion](https://github.com/keraion)
* Stricter recommended config for not_equals convention [#5580](https://github.com/sqlfluff/sqlfluff/pull/5580) [@alanmcruickshank](https://github.com/alanmcruickshank)
* CV01: Add options for ANSI and consistent style. [#5539](https://github.com/sqlfluff/sqlfluff/pull/5539) [@keraion](https://github.com/keraion)
* DuckDB: Fix `REPLACE` after `EXCLUDE`. Fix AL03 linting for wildcard like expression. [#5556](https://github.com/sqlfluff/sqlfluff/pull/5556) [@keraion](https://github.com/keraion)
* Clickhouse: Add `GLOBAL JOIN`, `GLOBAL IN`, and `PASTE JOIN` [#5560](https://github.com/sqlfluff/sqlfluff/pull/5560) [@keraion](https://github.com/keraion)
* [Docs] Use extended policy for identifier capitalisation in starter config [#5562](https://github.com/sqlfluff/sqlfluff/pull/5562) [@j-svensmark](https://github.com/j-svensmark)
* Build: linting black 24.1.0 rules update [#5573](https://github.com/sqlfluff/sqlfluff/pull/5573) [@keraion](https://github.com/keraion)
* Snowflake: Updating Snowflake dialect to pass acceptable RLS policy objects [#5559](https://github.com/sqlfluff/sqlfluff/pull/5559) [@k1drobot](https://github.com/k1drobot)
* Redshift Syntax: ALTER APPEND [#5545](https://github.com/sqlfluff/sqlfluff/pull/5545) [@OTooleMichael](https://github.com/OTooleMichael)
* DuckDB: Add ANTI, SEMI, ASOF, and POSITIONAL joins [#5544](https://github.com/sqlfluff/sqlfluff/pull/5544) [@keraion](https://github.com/keraion)
* MySQL: fix FIRST keyword in ALTER ADD/MODIFY [#5537](https://github.com/sqlfluff/sqlfluff/pull/5537) [@archer62](https://github.com/archer62)
* Postgres/DB2/Oracle: Fix comma join `LATERAL`. [#5533](https://github.com/sqlfluff/sqlfluff/pull/5533) [@keraion](https://github.com/keraion)
* Add new Rule AL09: Avoid Self Alias [#5528](https://github.com/sqlfluff/sqlfluff/pull/5528) [@aayushr7](https://github.com/aayushr7)
* Rule AL01: disabled for Oracle dialect [#5517](https://github.com/sqlfluff/sqlfluff/pull/5517) [@keraion](https://github.com/keraion)
* Postgres ALTER EXTENSION support: dialect & tests [#5527](https://github.com/sqlfluff/sqlfluff/pull/5527) [@remy-gohiring](https://github.com/remy-gohiring)
* SparkSQL: Add `UNPIVOT` syntax. Fix `TABLESAMPLE` aliases. [#5524](https://github.com/sqlfluff/sqlfluff/pull/5524) [@keraion](https://github.com/keraion)
* DuckDB: Added support for `PIVOT` and `UNPIVOT` [#5514](https://github.com/sqlfluff/sqlfluff/pull/5514) [@keraion](https://github.com/keraion)
* Fix parse error databricks window function starts with order by [#5493](https://github.com/sqlfluff/sqlfluff/pull/5493) [@snkekorfus](https://github.com/snkekorfus)
* Hive: allow UDTF to return multiple column aliases in SELECT [#5495](https://github.com/sqlfluff/sqlfluff/pull/5495) [@reata](https://github.com/reata)
* DB2: Add support for `DECLARE GLOBAL TEMPORARY TABLES`, `OFFSET`, `CALL`, and non-bracketed `VALUES` [#5508](https://github.com/sqlfluff/sqlfluff/pull/5508) [@keraion](https://github.com/keraion)
* DuckDB: Add CREATE OR REPLACE TABLE syntax [#5511](https://github.com/sqlfluff/sqlfluff/pull/5511) [@keraion](https://github.com/keraion)
* TSQL: Top and Distinct in same query [#5491](https://github.com/sqlfluff/sqlfluff/pull/5491) [@greg-finley](https://github.com/greg-finley)
* [Spark/Databricks] Fix: make COLUMNS in APPLY CHANGES INTO optional [#5498](https://github.com/sqlfluff/sqlfluff/pull/5498) [@rocwang](https://github.com/rocwang)
* SparkSQL: exclamation mark as logical not [#5500](https://github.com/sqlfluff/sqlfluff/pull/5500) [@reata](https://github.com/reata)
* SparkSQL: allow value in set_statement to be Java class name [#5504](https://github.com/sqlfluff/sqlfluff/pull/5504) [@reata](https://github.com/reata)
* SparkSQL: allow distribute/sort/cluster by at end of set operation [#5502](https://github.com/sqlfluff/sqlfluff/pull/5502) [@reata](https://github.com/reata)
* [CI] Add a few more mypy checks [#5505](https://github.com/sqlfluff/sqlfluff/pull/5505) [@Koyaani](https://github.com/Koyaani)
* Snowflake dialect: Add support for DATABASE ROLE in GRANT/REVOKE [#5490](https://github.com/sqlfluff/sqlfluff/pull/5490) [@sfc-gh-dgupta](https://github.com/sfc-gh-dgupta)
* DuckDB: Qualify and From-First [#5485](https://github.com/sqlfluff/sqlfluff/pull/5485) [@keraion](https://github.com/keraion)
* MySql: create table: allow null/not null in any position [#5473](https://github.com/sqlfluff/sqlfluff/pull/5473) [@archer62](https://github.com/archer62)
* Snowflake dialect: Support for CREATE DATABASE ROLE [#5475](https://github.com/sqlfluff/sqlfluff/pull/5475) [@sfc-gh-dgupta](https://github.com/sfc-gh-dgupta)
* Clickhouse Dialect - Support BackQuoted Identifiers [#5457](https://github.com/sqlfluff/sqlfluff/pull/5457) [@kaiyannameighu](https://github.com/kaiyannameighu)
* Change Color.lightgrey to have a white background - dark theme friendly [#5458](https://github.com/sqlfluff/sqlfluff/pull/5458) [@ryaminal](https://github.com/ryaminal)
* Fix indentation for single cube clause [#5462](https://github.com/sqlfluff/sqlfluff/pull/5462) [@tunetheweb](https://github.com/tunetheweb)
* Prep version 3.0.0a4 [#5455](https://github.com/sqlfluff/sqlfluff/pull/5455) [@github-actions](https://github.com/github-actions)
* Build out rule and fix serialisation [#5364](https://github.com/sqlfluff/sqlfluff/pull/5364) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add warning about github actions annotations limit [#5450](https://github.com/sqlfluff/sqlfluff/pull/5450) [@alanmcruickshank](https://github.com/alanmcruickshank)
* chore: remove unused line initialization in ParseContext [#5448](https://github.com/sqlfluff/sqlfluff/pull/5448) [@gvozdvmozgu](https://github.com/gvozdvmozgu)
* Refine CLI testing fixture [#5446](https://github.com/sqlfluff/sqlfluff/pull/5446) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Update black linting [#5447](https://github.com/sqlfluff/sqlfluff/pull/5447) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Prep version 3.0.0a3 [#5444](https://github.com/sqlfluff/sqlfluff/pull/5444) [@github-actions](https://github.com/github-actions)
* fix assertion in `test__api__lint_string_specific_exclude_single` [#5437](https://github.com/sqlfluff/sqlfluff/pull/5437) [@gvozdvmozgu](https://github.com/gvozdvmozgu)
* Databricks CLUSTER BY and OPTIMIZE [#5436](https://github.com/sqlfluff/sqlfluff/pull/5436) [@greg-finley](https://github.com/greg-finley)
* TSQL: ON DELETE NO ACTION [#5434](https://github.com/sqlfluff/sqlfluff/pull/5434) [@greg-finley](https://github.com/greg-finley)
* Snowflake dynamic table [#5435](https://github.com/sqlfluff/sqlfluff/pull/5435) [@greg-finley](https://github.com/greg-finley)
* Support parsing CONSTRAINT definitions when creating Delta Live Tables in SparkSQL/Databricks [#5438](https://github.com/sqlfluff/sqlfluff/pull/5438) [@rocwang](https://github.com/rocwang)
* adds few fixes for databricks/sparksql [#5431](https://github.com/sqlfluff/sqlfluff/pull/5431) [@markbaas](https://github.com/markbaas)
* TSQL: CREATE USER {FOR|FROM} LOGIN [#5426](https://github.com/sqlfluff/sqlfluff/pull/5426) [@greg-finley](https://github.com/greg-finley)
* Snowflake Create table order/noorder [#5421](https://github.com/sqlfluff/sqlfluff/pull/5421) [@greg-finley](https://github.com/greg-finley)
* Simplify Snowflake regexes [#5419](https://github.com/sqlfluff/sqlfluff/pull/5419) [@greg-finley](https://github.com/greg-finley)
* Permit .* after each tbl_name in multi-table delete syntax [#5408](https://github.com/sqlfluff/sqlfluff/pull/5408) [@yoichi](https://github.com/yoichi)
* Fix snowflake add search optimization grant [#5412](https://github.com/sqlfluff/sqlfluff/pull/5412) [@jongracecox](https://github.com/jongracecox)
* ANSI: Allow combination of UNION clause and WITH clause [#5413](https://github.com/sqlfluff/sqlfluff/pull/5413) [@yoichi](https://github.com/yoichi)
* SQLite: Allow block comments to be terminated by end of input [#5400](https://github.com/sqlfluff/sqlfluff/pull/5400) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Update publish github action to use kebab case [#5392](https://github.com/sqlfluff/sqlfluff/pull/5392) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Prep version 3.0.0a2 [#5391](https://github.com/sqlfluff/sqlfluff/pull/5391) [@github-actions](https://github.com/github-actions)
* Update publish actions and Dockerfile. [#5390](https://github.com/sqlfluff/sqlfluff/pull/5390) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Prep version 3.0.0a1 [#5381](https://github.com/sqlfluff/sqlfluff/pull/5381) [@github-actions](https://github.com/github-actions)
* Move the rest of pytest over to `pyproject.toml` [#5383](https://github.com/sqlfluff/sqlfluff/pull/5383) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Move doc8 over to pyproject [#5385](https://github.com/sqlfluff/sqlfluff/pull/5385) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Remove exceptions for typing stubs that now exist. [#5382](https://github.com/sqlfluff/sqlfluff/pull/5382) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Migrate to `pyproject.toml` for the core project. [#5373](https://github.com/sqlfluff/sqlfluff/pull/5373) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix the snippet from a pyproject.toml in configuration.rst [#5378](https://github.com/sqlfluff/sqlfluff/pull/5378) [@ishiis](https://github.com/ishiis)
* Snowflake: Support AlterNetworkPolicy Statements [#5377](https://github.com/sqlfluff/sqlfluff/pull/5377) [@WittierDinosaur](https://github.com/WittierDinosaur)
* postgres: add support for bodies of "language sql" functions [#5376](https://github.com/sqlfluff/sqlfluff/pull/5376) [@65278](https://github.com/65278)
* Add support for SET NAMES statement in MySQL [#5374](https://github.com/sqlfluff/sqlfluff/pull/5374) [@joaostorrer](https://github.com/joaostorrer)
* Fix GRANT ALL PRIVILEGES statement in MySQL [#5375](https://github.com/sqlfluff/sqlfluff/pull/5375) [@joaostorrer](https://github.com/joaostorrer)
* Another extraction of fixing logic. [#5365](https://github.com/sqlfluff/sqlfluff/pull/5365) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Remove root requirements.txt [#5372](https://github.com/sqlfluff/sqlfluff/pull/5372) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Drop support of python 3.7 [#5288](https://github.com/sqlfluff/sqlfluff/pull/5288) [@zhongjiajie](https://github.com/zhongjiajie)
* API configuration documentation [#5369](https://github.com/sqlfluff/sqlfluff/pull/5369) [@golergka](https://github.com/golergka)
* add listagg extras support in trino dialect [#5368](https://github.com/sqlfluff/sqlfluff/pull/5368) [@wjhrdy](https://github.com/wjhrdy)
* Allow ignoring of comments from indentation entirely #3311 [#5363](https://github.com/sqlfluff/sqlfluff/pull/5363) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Trino: Support Analyze statements [#5361](https://github.com/sqlfluff/sqlfluff/pull/5361) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Resolve #5327 (logging to stdout) [#5362](https://github.com/sqlfluff/sqlfluff/pull/5362) [@alanmcruickshank](https://github.com/alanmcruickshank)

## New Contributors

* [@edpft](https://github.com/edpft) made their first contribution in [#5657](https://github.com/sqlfluff/sqlfluff/pull/5657)
* [@maoxingda](https://github.com/maoxingda) made their first contribution in [#5594](https://github.com/sqlfluff/sqlfluff/pull/5594)
* [@Jefffrey](https://github.com/Jefffrey) made their first contribution in [#5613](https://github.com/sqlfluff/sqlfluff/pull/5613)
* [@kkozhakin](https://github.com/kkozhakin) made their first contribution in [#5546](https://github.com/sqlfluff/sqlfluff/pull/5546)
* [@gshen7](https://github.com/gshen7) made their first contribution in [#5621](https://github.com/sqlfluff/sqlfluff/pull/5621)
* [@PolitePp](https://github.com/PolitePp) made their first contribution in [#5640](https://github.com/sqlfluff/sqlfluff/pull/5640)
* [@DannyMor](https://github.com/DannyMor) made their first contribution in [#5635](https://github.com/sqlfluff/sqlfluff/pull/5635)
* [@mitchellvanrijkom](https://github.com/mitchellvanrijkom) made their first contribution in [#5615](https://github.com/sqlfluff/sqlfluff/pull/5615)
* [@ryaminal](https://github.com/ryaminal) made their first contribution in [#5458](https://github.com/sqlfluff/sqlfluff/pull/5458)
* [@sfc-gh-dgupta](https://github.com/sfc-gh-dgupta) made their first contribution in [#5475](https://github.com/sqlfluff/sqlfluff/pull/5475)
* [@archer62](https://github.com/archer62) made their first contribution in [#5473](https://github.com/sqlfluff/sqlfluff/pull/5473)
* [@keraion](https://github.com/keraion) made their first contribution in [#5485](https://github.com/sqlfluff/sqlfluff/pull/5485)
* [@Koyaani](https://github.com/Koyaani) made their first contribution in [#5505](https://github.com/sqlfluff/sqlfluff/pull/5505)
* [@snkekorfus](https://github.com/snkekorfus) made their first contribution in [#5493](https://github.com/sqlfluff/sqlfluff/pull/5493)
* [@remy-gohiring](https://github.com/remy-gohiring) made their first contribution in [#5527](https://github.com/sqlfluff/sqlfluff/pull/5527)
* [@aayushr7](https://github.com/aayushr7) made their first contribution in [#5528](https://github.com/sqlfluff/sqlfluff/pull/5528)
* [@k1drobot](https://github.com/k1drobot) made their first contribution in [#5559](https://github.com/sqlfluff/sqlfluff/pull/5559)
* [@alangner](https://github.com/alangner) made their first contribution in [#5574](https://github.com/sqlfluff/sqlfluff/pull/5574)
* [@fnimick](https://github.com/fnimick) made their first contribution in [#5577](https://github.com/sqlfluff/sqlfluff/pull/5577)
* [@jongracecox](https://github.com/jongracecox) made their first contribution in [#5412](https://github.com/sqlfluff/sqlfluff/pull/5412)
* [@markbaas](https://github.com/markbaas) made their first contribution in [#5431](https://github.com/sqlfluff/sqlfluff/pull/5431)
* [@rocwang](https://github.com/rocwang) made their first contribution in [#5438](https://github.com/sqlfluff/sqlfluff/pull/5438)
* [@gvozdvmozgu](https://github.com/gvozdvmozgu) made their first contribution in [#5437](https://github.com/sqlfluff/sqlfluff/pull/5437)
* [@wjhrdy](https://github.com/wjhrdy) made their first contribution in [#5368](https://github.com/sqlfluff/sqlfluff/pull/5368)
* [@golergka](https://github.com/golergka) made their first contribution in [#5369](https://github.com/sqlfluff/sqlfluff/pull/5369)
* [@65278](https://github.com/65278) made their first contribution in [#5376](https://github.com/sqlfluff/sqlfluff/pull/5376)
* [@ishiis](https://github.com/ishiis) made their first contribution in [#5378](https://github.com/sqlfluff/sqlfluff/pull/5378)

## [3.0.0a6] - 2024-03-05

## Highlights

This introduces some memory optimisations in the linting operation which
prevent a major cause of crashes when linting large projects. As part of that
we've also deprecated the `--force` option on `sqlfluff fix` and made that
the default behaviour (the associated memory optimisations will come shortly).

This also removes the long since deprecated `--disable_progress_bar` option
(which was replaced by the kabab-case `--disable-progress-bar` more than a
year ago).

On top of that this release also introduces the `vertica` dialect for the
first time, and a whole host of bugfixes and improvements to other dialects.

This release should be considered a release candidate for the final `3.0.0`
release which will follow shortly in the next few days unless any other
major issues are found.

Thanks particularly to the **seven** new contributors we saw in this release 🏆🎉.

## What’s Changed

* Add Support for Databricks `CREATE FUNCTION` Syntax in SparkSQL Parser [#5615](https://github.com/sqlfluff/sqlfluff/pull/5615) [@mitchellvanrijkom](https://github.com/mitchellvanrijkom)
* Swap fix `--force` for `--check` [#5650](https://github.com/sqlfluff/sqlfluff/pull/5650) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Remove `DeprecatedOption` [#5649](https://github.com/sqlfluff/sqlfluff/pull/5649) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Resolve broken loop limit test [#5651](https://github.com/sqlfluff/sqlfluff/pull/5651) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake: Move NOTIFY to non-reserved words [#5645](https://github.com/sqlfluff/sqlfluff/pull/5645) [@greg-finley](https://github.com/greg-finley)
* BigQuery: GROUP BY ALL [#5646](https://github.com/sqlfluff/sqlfluff/pull/5646) [@greg-finley](https://github.com/greg-finley)
* chore: use pre-calculated `_code_indices` in `BaseSegment::raw_segmen… [#5644](https://github.com/sqlfluff/sqlfluff/pull/5644) [@gvozdvmozgu](https://github.com/gvozdvmozgu)
* Fix Snowflake Semistructured identifier parsing regex-expression [#5635](https://github.com/sqlfluff/sqlfluff/pull/5635) [@DannyMor](https://github.com/DannyMor)
* Postgres: Update ReferentialActionGrammar to support sets of columns [#5628](https://github.com/sqlfluff/sqlfluff/pull/5628) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Snowflake: Add syntax for masking policy force [#5629](https://github.com/sqlfluff/sqlfluff/pull/5629) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: Allow nested block comments [#5630](https://github.com/sqlfluff/sqlfluff/pull/5630) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: Add Create, Alter, Drop Statistics [#5631](https://github.com/sqlfluff/sqlfluff/pull/5631) [@WittierDinosaur](https://github.com/WittierDinosaur)
* T-SQL Fix relative sql filepath lexer [#5632](https://github.com/sqlfluff/sqlfluff/pull/5632) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Tech Debt: Replace some sequences with their Ref equivalents [#5633](https://github.com/sqlfluff/sqlfluff/pull/5633) [@WittierDinosaur](https://github.com/WittierDinosaur)
* ANSI/MYSQL: Support Create Role If Not Exists [#5634](https://github.com/sqlfluff/sqlfluff/pull/5634) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Add Vertica dialect [#5640](https://github.com/sqlfluff/sqlfluff/pull/5640) [@PolitePp](https://github.com/PolitePp)
* Add Support for Snowflake Materialised View and Column Masking Policy [#5637](https://github.com/sqlfluff/sqlfluff/pull/5637) [@ulixius9](https://github.com/ulixius9)
* [snowflake dialect] support ALTER TABLE ... ADD COLUMN IF NOT EXISTS [#5621](https://github.com/sqlfluff/sqlfluff/pull/5621) [@gshen7](https://github.com/gshen7)
* SQLite: Make `DISTINCT FROM` optional; SQLite/TSQL/Exasol: Nothing'd `NanLiteralSegment` [#5620](https://github.com/sqlfluff/sqlfluff/pull/5620) [@keraion](https://github.com/keraion)
* Upgrade greenplum dialect [#5546](https://github.com/sqlfluff/sqlfluff/pull/5546) [@kkozhakin](https://github.com/kkozhakin)
* Oracle: parse length qualifier in types [#5613](https://github.com/sqlfluff/sqlfluff/pull/5613) [@Jefffrey](https://github.com/Jefffrey)
* Multiple Dialects: Fix handling of nested sets expressions [#5606](https://github.com/sqlfluff/sqlfluff/pull/5606) [@keraion](https://github.com/keraion)
* DB2: Add labeled durations and special registers [#5612](https://github.com/sqlfluff/sqlfluff/pull/5612) [@keraion](https://github.com/keraion)
* Sparksql: Fix `LATERAL VIEW` following `JOIN`; `CLUSTER|SORT|DISTRIBUTE BY` or `QUALIFY` without `FROM` [#5602](https://github.com/sqlfluff/sqlfluff/pull/5602) [@keraion](https://github.com/keraion)
* File helpers and config test parameterisation. [#5579](https://github.com/sqlfluff/sqlfluff/pull/5579) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Memory overhead optimisations during linting [#5585](https://github.com/sqlfluff/sqlfluff/pull/5585) [@alanmcruickshank](https://github.com/alanmcruickshank)
* fix: multiple columns foreign key constraint (#5592) [#5594](https://github.com/sqlfluff/sqlfluff/pull/5594) [@maoxingda](https://github.com/maoxingda)
* [CI] Add `no_implicit_reexport` mypy check [#5509](https://github.com/sqlfluff/sqlfluff/pull/5509) [@Koyaani](https://github.com/Koyaani)

## New Contributors
* [@maoxingda](https://github.com/maoxingda) made their first contribution in [#5594](https://github.com/sqlfluff/sqlfluff/pull/5594)
* [@Jefffrey](https://github.com/Jefffrey) made their first contribution in [#5613](https://github.com/sqlfluff/sqlfluff/pull/5613)
* [@kkozhakin](https://github.com/kkozhakin) made their first contribution in [#5546](https://github.com/sqlfluff/sqlfluff/pull/5546)
* [@gshen7](https://github.com/gshen7) made their first contribution in [#5621](https://github.com/sqlfluff/sqlfluff/pull/5621)
* [@PolitePp](https://github.com/PolitePp) made their first contribution in [#5640](https://github.com/sqlfluff/sqlfluff/pull/5640)
* [@DannyMor](https://github.com/DannyMor) made their first contribution in [#5635](https://github.com/sqlfluff/sqlfluff/pull/5635)
* [@mitchellvanrijkom](https://github.com/mitchellvanrijkom) made their first contribution in [#5615](https://github.com/sqlfluff/sqlfluff/pull/5615)

## [3.0.0a5] - 2024-01-30

## Highlights

This release primarily brings through a large set of dialect improvements and
bugfixes from over the holiday period. Notably also:

* A change in the default behaviour for `convention.not_equals`. The new default
  is to be `consistent`, which is slightly more relaxed than the original
  behaviour.
* A new rule (`aliasing.self_alias.column`) which prevents aliasing a column
  as itself.
* Disables `AL01` (`aliasing.table`) by default for Oracle.

This release also saw **ELEVEN** new contributors in this release 🎉🎉🏆🏆🎉🎉.
Great to see so many new people getting involved with the project. Thank You 🙏.

## What’s Changed

* Add support & test for postgres alter policy with multiple clauses [#5577](https://github.com/sqlfluff/sqlfluff/pull/5577) [@fnimick](https://github.com/fnimick)
* Update github actions to latest versions [#5584](https://github.com/sqlfluff/sqlfluff/pull/5584) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Allows using dbt cross project ref in jinja templater [#5574](https://github.com/sqlfluff/sqlfluff/pull/5574) [@alangner](https://github.com/alangner)
* Improve support for Jinja templater plugins with custom tags [#5543](https://github.com/sqlfluff/sqlfluff/pull/5543) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* Databricks: fix `EXCEPT` with qualified column reference [#5557](https://github.com/sqlfluff/sqlfluff/pull/5557) [@keraion](https://github.com/keraion)
* Stricter recommended config for not_equals convention [#5580](https://github.com/sqlfluff/sqlfluff/pull/5580) [@alanmcruickshank](https://github.com/alanmcruickshank)
* CV01: Add options for ANSI and consistent style. [#5539](https://github.com/sqlfluff/sqlfluff/pull/5539) [@keraion](https://github.com/keraion)
* DuckDB: Fix `REPLACE` after `EXCLUDE`. Fix AL03 linting for wildcard like expression. [#5556](https://github.com/sqlfluff/sqlfluff/pull/5556) [@keraion](https://github.com/keraion)
* Clickhouse: Add `GLOBAL JOIN`, `GLOBAL IN`, and `PASTE JOIN` [#5560](https://github.com/sqlfluff/sqlfluff/pull/5560) [@keraion](https://github.com/keraion)
* [Docs] Use extended policy for identifier capitalisation in starter config [#5562](https://github.com/sqlfluff/sqlfluff/pull/5562) [@j-svensmark](https://github.com/j-svensmark)
* Build: linting black 24.1.0 rules update [#5573](https://github.com/sqlfluff/sqlfluff/pull/5573) [@keraion](https://github.com/keraion)
* Snowflake: Updating Snowflake dialect to pass acceptable RLS policy objects [#5559](https://github.com/sqlfluff/sqlfluff/pull/5559) [@k1drobot](https://github.com/k1drobot)
* Redshift Syntax: ALTER APPEND [#5545](https://github.com/sqlfluff/sqlfluff/pull/5545) [@OTooleMichael](https://github.com/OTooleMichael)
* DuckDB: Add ANTI, SEMI, ASOF, and POSITIONAL joins [#5544](https://github.com/sqlfluff/sqlfluff/pull/5544) [@keraion](https://github.com/keraion)
* MySQL: fix FIRST keyword in ALTER ADD/MODIFY [#5537](https://github.com/sqlfluff/sqlfluff/pull/5537) [@archer62](https://github.com/archer62)
* Postgres/DB2/Oracle: Fix comma join `LATERAL`. [#5533](https://github.com/sqlfluff/sqlfluff/pull/5533) [@keraion](https://github.com/keraion)
* Add new Rule AL09: Avoid Self Alias [#5528](https://github.com/sqlfluff/sqlfluff/pull/5528) [@aayushr7](https://github.com/aayushr7)
* Rule AL01: disabled for Oracle dialect [#5517](https://github.com/sqlfluff/sqlfluff/pull/5517) [@keraion](https://github.com/keraion)
* Postgres ALTER EXTENSION support: dialect & tests [#5527](https://github.com/sqlfluff/sqlfluff/pull/5527) [@remy-gohiring](https://github.com/remy-gohiring)
* SparkSQL: Add `UNPIVOT` syntax. Fix `TABLESAMPLE` aliases. [#5524](https://github.com/sqlfluff/sqlfluff/pull/5524) [@keraion](https://github.com/keraion)
* DuckDB: Added support for `PIVOT` and `UNPIVOT` [#5514](https://github.com/sqlfluff/sqlfluff/pull/5514) [@keraion](https://github.com/keraion)
* Fix parse error databricks window function starts with order by [#5493](https://github.com/sqlfluff/sqlfluff/pull/5493) [@snkekorfus](https://github.com/snkekorfus)
* Hive: allow UDTF to return multiple column aliases in SELECT [#5495](https://github.com/sqlfluff/sqlfluff/pull/5495) [@reata](https://github.com/reata)
* DB2: Add support for `DECLARE GLOBAL TEMPORARY TABLES`, `OFFSET`, `CALL`, and non-bracketed `VALUES` [#5508](https://github.com/sqlfluff/sqlfluff/pull/5508) [@keraion](https://github.com/keraion)
* DuckDB: Add CREATE OR REPLACE TABLE syntax [#5511](https://github.com/sqlfluff/sqlfluff/pull/5511) [@keraion](https://github.com/keraion)
* TSQL: Top and Distinct in same query [#5491](https://github.com/sqlfluff/sqlfluff/pull/5491) [@greg-finley](https://github.com/greg-finley)
* [Spark/Databricks] Fix: make COLUMNS in APPLY CHANGES INTO optional [#5498](https://github.com/sqlfluff/sqlfluff/pull/5498) [@rocwang](https://github.com/rocwang)
* SparkSQL: exclamation mark as logical not [#5500](https://github.com/sqlfluff/sqlfluff/pull/5500) [@reata](https://github.com/reata)
* SparkSQL: allow value in set_statement to be Java class name [#5504](https://github.com/sqlfluff/sqlfluff/pull/5504) [@reata](https://github.com/reata)
* SparkSQL: allow distribute/sort/cluster by at end of set operation [#5502](https://github.com/sqlfluff/sqlfluff/pull/5502) [@reata](https://github.com/reata)
* [CI] Add a few more mypy checks [#5505](https://github.com/sqlfluff/sqlfluff/pull/5505) [@Koyaani](https://github.com/Koyaani)
* Snowflake dialect: Add support for DATABASE ROLE in GRANT/REVOKE [#5490](https://github.com/sqlfluff/sqlfluff/pull/5490) [@sfc-gh-dgupta](https://github.com/sfc-gh-dgupta)
* DuckDB: Qualify and From-First [#5485](https://github.com/sqlfluff/sqlfluff/pull/5485) [@keraion](https://github.com/keraion)
* MySql: create table: allow null/not null in any position [#5473](https://github.com/sqlfluff/sqlfluff/pull/5473) [@archer62](https://github.com/archer62)
* Snowflake dialect: Support for CREATE DATABASE ROLE [#5475](https://github.com/sqlfluff/sqlfluff/pull/5475) [@sfc-gh-dgupta](https://github.com/sfc-gh-dgupta)
* Clickhouse Dialect - Support BackQuoted Identifiers [#5457](https://github.com/sqlfluff/sqlfluff/pull/5457) [@kaiyannameighu](https://github.com/kaiyannameighu)
* Change Color.lightgrey to have a white background - dark theme friendly [#5458](https://github.com/sqlfluff/sqlfluff/pull/5458) [@ryaminal](https://github.com/ryaminal)
* Fix indentation for single cube clause [#5462](https://github.com/sqlfluff/sqlfluff/pull/5462) [@tunetheweb](https://github.com/tunetheweb)

## New Contributors
* [@ryaminal](https://github.com/ryaminal) made their first contribution in [#5458](https://github.com/sqlfluff/sqlfluff/pull/5458)
* [@sfc-gh-dgupta](https://github.com/sfc-gh-dgupta) made their first contribution in [#5475](https://github.com/sqlfluff/sqlfluff/pull/5475)
* [@archer62](https://github.com/archer62) made their first contribution in [#5473](https://github.com/sqlfluff/sqlfluff/pull/5473)
* [@keraion](https://github.com/keraion) made their first contribution in [#5485](https://github.com/sqlfluff/sqlfluff/pull/5485)
* [@Koyaani](https://github.com/Koyaani) made their first contribution in [#5505](https://github.com/sqlfluff/sqlfluff/pull/5505)
* [@snkekorfus](https://github.com/snkekorfus) made their first contribution in [#5493](https://github.com/sqlfluff/sqlfluff/pull/5493)
* [@remy-gohiring](https://github.com/remy-gohiring) made their first contribution in [#5527](https://github.com/sqlfluff/sqlfluff/pull/5527)
* [@aayushr7](https://github.com/aayushr7) made their first contribution in [#5528](https://github.com/sqlfluff/sqlfluff/pull/5528)
* [@k1drobot](https://github.com/k1drobot) made their first contribution in [#5559](https://github.com/sqlfluff/sqlfluff/pull/5559)
* [@alangner](https://github.com/alangner) made their first contribution in [#5574](https://github.com/sqlfluff/sqlfluff/pull/5574)
* [@fnimick](https://github.com/fnimick) made their first contribution in [#5577](https://github.com/sqlfluff/sqlfluff/pull/5577)

## [3.0.0a4] - 2023-12-05

## Highlights

This release makes a breaking change to the serialized output of the
CLI (and by extension, any of the serialized outputs of the API).

* The serialised output for `sqlfluff lint` now contains more information
  about the span of linting issues and initial proposed fixes. Beside the *new*
  fields, the original fields of `line_pos` and `line_no` have been
  renamed to `start_line_pos` and `start_line_no`, to distinguish
  them from the new fields starting `end_*`.

* The default `annotation_level` set by the `--annotation-level`
  option on the `sqlfluff lint` command has been changed from `notice`
  to `warning`, to better distinguish linting errors from warnings, which
  always now have the level of `notice`. This is only relevant when using
  the `github-annotation` or `github-annotation-native` formats.

## What’s Changed

* Build out rule and fix serialisation [#5364](https://github.com/sqlfluff/sqlfluff/pull/5364) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add warning about github actions annotations limit [#5450](https://github.com/sqlfluff/sqlfluff/pull/5450) [@alanmcruickshank](https://github.com/alanmcruickshank)
* chore: remove unused line initialization in ParseContext [#5448](https://github.com/sqlfluff/sqlfluff/pull/5448) [@gvozdvmozgu](https://github.com/gvozdvmozgu)
* Refine CLI testing fixture [#5446](https://github.com/sqlfluff/sqlfluff/pull/5446) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Update black linting [#5447](https://github.com/sqlfluff/sqlfluff/pull/5447) [@alanmcruickshank](https://github.com/alanmcruickshank)

## [3.0.0a3] - 2023-11-29

## Highlights

This brings no further _breaking_ changes on top of `3.0.0a2`, but instead
releases a few of the more minor fixes flowing through while other breaking
changes are staged in. In particular there are a few dialect improvements
for Snowflake, TSQL, SQLite and Databricks alongsids a few further
improvements to deployment scripts off the back of earlier changes for `3.x`.

## What’s Changed

* fix assertion in `test__api__lint_string_specific_exclude_single` [#5437](https://github.com/sqlfluff/sqlfluff/pull/5437) [@gvozdvmozgu](https://github.com/gvozdvmozgu)
* Databricks CLUSTER BY and OPTIMIZE [#5436](https://github.com/sqlfluff/sqlfluff/pull/5436) [@greg-finley](https://github.com/greg-finley)
* TSQL: ON DELETE NO ACTION [#5434](https://github.com/sqlfluff/sqlfluff/pull/5434) [@greg-finley](https://github.com/greg-finley)
* Snowflake dynamic table [#5435](https://github.com/sqlfluff/sqlfluff/pull/5435) [@greg-finley](https://github.com/greg-finley)
* Support parsing CONSTRAINT definitions when creating Delta Live Tables in SparkSQL/Databricks [#5438](https://github.com/sqlfluff/sqlfluff/pull/5438) [@rocwang](https://github.com/rocwang)
* adds few fixes for databricks/sparksql [#5431](https://github.com/sqlfluff/sqlfluff/pull/5431) [@markbaas](https://github.com/markbaas)
* TSQL: CREATE USER {FOR|FROM} LOGIN [#5426](https://github.com/sqlfluff/sqlfluff/pull/5426) [@greg-finley](https://github.com/greg-finley)
* Snowflake Create table order/noorder [#5421](https://github.com/sqlfluff/sqlfluff/pull/5421) [@greg-finley](https://github.com/greg-finley)
* Simplify Snowflake regexes [#5419](https://github.com/sqlfluff/sqlfluff/pull/5419) [@greg-finley](https://github.com/greg-finley)
* Permit .* after each tbl_name in multi-table delete syntax [#5408](https://github.com/sqlfluff/sqlfluff/pull/5408) [@yoichi](https://github.com/yoichi)
* Fix snowflake add search optimization grant [#5412](https://github.com/sqlfluff/sqlfluff/pull/5412) [@jongracecox](https://github.com/jongracecox)
* ANSI: Allow combination of UNION clause and WITH clause [#5413](https://github.com/sqlfluff/sqlfluff/pull/5413) [@yoichi](https://github.com/yoichi)
* SQLite: Allow block comments to be terminated by end of input [#5400](https://github.com/sqlfluff/sqlfluff/pull/5400) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Update publish github action to use kebab case [#5392](https://github.com/sqlfluff/sqlfluff/pull/5392) [@alanmcruickshank](https://github.com/alanmcruickshank)

## New Contributors

* [@jongracecox](https://github.com/jongracecox) made their first contribution in [#5412](https://github.com/sqlfluff/sqlfluff/pull/5412)
* [@markbaas](https://github.com/markbaas) made their first contribution in [#5431](https://github.com/sqlfluff/sqlfluff/pull/5431)
* [@rocwang](https://github.com/rocwang) made their first contribution in [#5438](https://github.com/sqlfluff/sqlfluff/pull/5438)
* [@gvozdvmozgu](https://github.com/gvozdvmozgu) made their first contribution in [#5437](https://github.com/sqlfluff/sqlfluff/pull/5437)

## [3.0.0a2] - 2023-11-09

## Highlights

The initial 3.0.0a1 release failed to build a docker image, this resolves
that issue.

## What’s Changed

* Update publish actions and Dockerfile. [#5390](https://github.com/sqlfluff/sqlfluff/pull/5390) [@alanmcruickshank](https://github.com/alanmcruickshank)


## [3.0.0a1] - 2023-11-08

## Highlights

This release makes a couple of potentially breaking changes:

* It drops support for python 3.7, which reached end of life in June 2023.

* It migrates to `pyproject.toml` rather than `setup.cfg` as the python
  packaging configuration file (although keeping `setuptools` as the default backend).

Further breaking changes may be made as part of the full 3.0.0 release, but this
alpha release is designed to test the new packaging changes for any issues before
releasing a stable version.

## What’s Changed

* Move the rest of pytest over to `pyproject.toml` [#5383](https://github.com/sqlfluff/sqlfluff/pull/5383) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Move doc8 over to pyproject [#5385](https://github.com/sqlfluff/sqlfluff/pull/5385) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Remove exceptions for typing stubs that now exist. [#5382](https://github.com/sqlfluff/sqlfluff/pull/5382) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Migrate to `pyproject.toml` for the core project. [#5373](https://github.com/sqlfluff/sqlfluff/pull/5373) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix the snippet from a pyproject.toml in configuration.rst [#5378](https://github.com/sqlfluff/sqlfluff/pull/5378) [@ishiis](https://github.com/ishiis)
* Snowflake: Support AlterNetworkPolicy Statements [#5377](https://github.com/sqlfluff/sqlfluff/pull/5377) [@WittierDinosaur](https://github.com/WittierDinosaur)
* postgres: add support for bodies of "language sql" functions [#5376](https://github.com/sqlfluff/sqlfluff/pull/5376) [@65278](https://github.com/65278)
* Add support for SET NAMES statement in MySQL [#5374](https://github.com/sqlfluff/sqlfluff/pull/5374) [@joaostorrer](https://github.com/joaostorrer)
* Fix GRANT ALL PRIVILEGES statement in MySQL [#5375](https://github.com/sqlfluff/sqlfluff/pull/5375) [@joaostorrer](https://github.com/joaostorrer)
* Another extraction of fixing logic. [#5365](https://github.com/sqlfluff/sqlfluff/pull/5365) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Remove root requirements.txt [#5372](https://github.com/sqlfluff/sqlfluff/pull/5372) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Drop support of python 3.7 [#5288](https://github.com/sqlfluff/sqlfluff/pull/5288) [@zhongjiajie](https://github.com/zhongjiajie)
* API configuration documentation [#5369](https://github.com/sqlfluff/sqlfluff/pull/5369) [@golergka](https://github.com/golergka)
* add listagg extras support in trino dialect [#5368](https://github.com/sqlfluff/sqlfluff/pull/5368) [@wjhrdy](https://github.com/wjhrdy)
* Allow ignoring of comments from indentation entirely #3311 [#5363](https://github.com/sqlfluff/sqlfluff/pull/5363) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Trino: Support Analyze statements [#5361](https://github.com/sqlfluff/sqlfluff/pull/5361) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Resolve #5327 (logging to stdout) [#5362](https://github.com/sqlfluff/sqlfluff/pull/5362) [@alanmcruickshank](https://github.com/alanmcruickshank)


## New Contributors
* [@wjhrdy](https://github.com/wjhrdy) made their first contribution in [#5368](https://github.com/sqlfluff/sqlfluff/pull/5368)
* [@golergka](https://github.com/golergka) made their first contribution in [#5369](https://github.com/sqlfluff/sqlfluff/pull/5369)
* [@65278](https://github.com/65278) made their first contribution in [#5376](https://github.com/sqlfluff/sqlfluff/pull/5376)
* [@ishiis](https://github.com/ishiis) made their first contribution in [#5378](https://github.com/sqlfluff/sqlfluff/pull/5378)

## [2.3.5] - 2023-10-27

## Highlights

This is a fairly minor release, primarily bugfixes and dialect improvements.

For python API users, there's the addition of a public method on the `FluffConfig`
object allowing the construction of a config object from multiple strings to
mimic the effect of nested config files in the CLI.

This release also includes a selection of internal refactoring and reorganisation
to support future development work.

This also sees the first contributions by [@ShubhamJagtap2000](https://github.com/ShubhamJagtap2000)
& [@kang8](https://github.com/kang8), particularly notable in that both were
contributions to SQLFluff documentation! 🎉🎉🏆🎉🎉

## What’s Changed

* One (very) small typing improvements [#5355](https://github.com/sqlfluff/sqlfluff/pull/5355) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Unpick dependencies between modules in `sqlfluff.core` [#5348](https://github.com/sqlfluff/sqlfluff/pull/5348) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Resolve SparkSQL re-parsing issue + test validation in test suite. [#5351](https://github.com/sqlfluff/sqlfluff/pull/5351) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake: Support ALTER MASKING POLICY [#5350](https://github.com/sqlfluff/sqlfluff/pull/5350) [@jmks](https://github.com/jmks)
* Add a public API for nesting config strings. [#5349](https://github.com/sqlfluff/sqlfluff/pull/5349) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Update handling of dbt compilation errors [#5345](https://github.com/sqlfluff/sqlfluff/pull/5345) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake - Extend Column Default Constraint [#5343](https://github.com/sqlfluff/sqlfluff/pull/5343) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Fix the dbt anchor link in the realworld documentation [#5341](https://github.com/sqlfluff/sqlfluff/pull/5341) [@kang8](https://github.com/kang8)
* Update README.md [#5340](https://github.com/sqlfluff/sqlfluff/pull/5340) [@ShubhamJagtap2000](https://github.com/ShubhamJagtap2000)
* Logic to render variants of Jinja templates for more coverage. [#5339](https://github.com/sqlfluff/sqlfluff/pull/5339) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Templater slicing refactoring of `RawFileSlice` [#5338](https://github.com/sqlfluff/sqlfluff/pull/5338) [@alanmcruickshank](https://github.com/alanmcruickshank)
* BigQuery: Support multiple statements in the `BEGIN..EXCEPTION..END` [#5322](https://github.com/sqlfluff/sqlfluff/pull/5322) [@abdel](https://github.com/abdel)
* Remove codecov traces [#5337](https://github.com/sqlfluff/sqlfluff/pull/5337) [@alanmcruickshank](https://github.com/alanmcruickshank)

## New Contributors

* [@ShubhamJagtap2000](https://github.com/ShubhamJagtap2000) made their first contribution in [#5340](https://github.com/sqlfluff/sqlfluff/pull/5340)
* [@kang8](https://github.com/kang8) made their first contribution in [#5341](https://github.com/sqlfluff/sqlfluff/pull/5341)

## [2.3.4] - 2023-10-17

## Highlights

This is a fairly small bugfix release, mostly to resolve a bug introduced
in 2.3.3 with commas and LT09. This also includes a couple of additional
small performance improvements and some dialect improvements for Oracle,
BigQuery and MySQL.

Thanks in particular to [@bonnal-enzo](https://github.com/bonnal-enzo) who
made their first contribution as part of this release 🎉🎉🏆🎉🎉.

## What’s Changed

* Commas fix in LT09 [#5335](https://github.com/sqlfluff/sqlfluff/pull/5335) [@alanmcruickshank](https://github.com/alanmcruickshank)
* UUID Comparisons [#5332](https://github.com/sqlfluff/sqlfluff/pull/5332) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Two depth map performance improvements [#5333](https://github.com/sqlfluff/sqlfluff/pull/5333) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Stash parent idx with parent reference [#5331](https://github.com/sqlfluff/sqlfluff/pull/5331) [@alanmcruickshank](https://github.com/alanmcruickshank)
* `Set` to `FrozenSet` in segment class_types [#5334](https://github.com/sqlfluff/sqlfluff/pull/5334) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add support for ANY_VALUE( _ HAVING MIN/MAX _ ) to BigQuery dialect [#5321](https://github.com/sqlfluff/sqlfluff/pull/5321) [@bonnal-enzo](https://github.com/bonnal-enzo)
* Fix parsing error when using quoted slash in Oracle [#5323](https://github.com/sqlfluff/sqlfluff/pull/5323) [@joaostorrer](https://github.com/joaostorrer)
* Add support for functions and procedures calls via database link in Oracle [#5326](https://github.com/sqlfluff/sqlfluff/pull/5326) [@joaostorrer](https://github.com/joaostorrer)
* Fix parsing error with table name '_' in MySQL [#5324](https://github.com/sqlfluff/sqlfluff/pull/5324) [@joaostorrer](https://github.com/joaostorrer)

## New Contributors

* [@bonnal-enzo](https://github.com/bonnal-enzo) made their first contribution in [#5321](https://github.com/sqlfluff/sqlfluff/pull/5321)

## [2.3.3] - 2023-10-13

## Highlights

There's a *lot* in this release. Most of it is under the covers and so shouldn't
cause any breaking changes for most users. If your use case depends on some of the
internals of SQLFluff, you may find some breaking changes. The bigger changes are:

- Python 3.12 support is now official (although older releases may also work as
  only a few changes were required for full 3.12 support).
- We've done a significant re-write of the parsing engine to remove some unnecessary
  segment manipulation and get us closer to "single pass" parsing. This changes the
  internal API being used on any `.match()` methods, and also removes the
  `parse_grammar` attribute on any dialect segments. We are not aware of any 3rd party
  libraries which rely on these APIs however and so have not triggered a more major
  release. These lead to significant performance improvements during parsing.
- Standardisation of terminators in the parser, and the introduction of the `ParseMode`
  option has enabled the removal of the `StartsWith`, `GreedyUntil` and
  `EphemeralSegment` parser classes.
- Several validation checks have been revised in this release, which should both
  improve performance (by reducing duplication), but also be more effective in
  preventing the application of any fixes which would result in unparsable files.

Alongside the big things this also includes a host of bugfixes, dialect improvements
and CI/testing improvements.

This release also sees a bumper crop of new contributors, thanks to
[@dehume](https://github.com/dehume), [@andychannery](https://github.com/andychannery),
[@Kylea650](https://github.com/Kylea650), [@robin-alphasophia](https://github.com/robin-alphasophia),
[@jtbg](https://github.com/jtbg), [@r-petit](https://github.com/r-petit),
[@bpfaust](https://github.com/bpfaust) & [@freewaydev](https://github.com/freewaydev)
who all made the first contributions in this release! 🎉🎉🎉

## What’s Changed

* Oracle space between alias and column reference [#5313](https://github.com/sqlfluff/sqlfluff/pull/5313) [@joaostorrer](https://github.com/joaostorrer)
* Don't apply LT05 on templated rebreak locations #5096 [#5318](https://github.com/sqlfluff/sqlfluff/pull/5318) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Disable JJ01 unless jinja active [#5319](https://github.com/sqlfluff/sqlfluff/pull/5319) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Cache the `BaseSegment` hash in reflow [#5320](https://github.com/sqlfluff/sqlfluff/pull/5320) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Better error reporting for invalid macros [#5317](https://github.com/sqlfluff/sqlfluff/pull/5317) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add support for begin atomic functions in Postgres [#5316](https://github.com/sqlfluff/sqlfluff/pull/5316) [@joaostorrer](https://github.com/joaostorrer)
* Fix parsing when statement uses plus_sign_join and function in Oracle [#5315](https://github.com/sqlfluff/sqlfluff/pull/5315) [@joaostorrer](https://github.com/joaostorrer)
* Update rule docs with correct config [#5314](https://github.com/sqlfluff/sqlfluff/pull/5314) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Resolve #5258. More robust algorithm for multiline fix. [#5309](https://github.com/sqlfluff/sqlfluff/pull/5309) [@alanmcruickshank](https://github.com/alanmcruickshank)
* BigQuery: Add support for `BEGIN..EXCEPTION...END` block [#5307](https://github.com/sqlfluff/sqlfluff/pull/5307) [@abdel](https://github.com/abdel)
* Refine placement of metas around templated blocks [#5294](https://github.com/sqlfluff/sqlfluff/pull/5294) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Extend ruff checking to docstring rules [#5302](https://github.com/sqlfluff/sqlfluff/pull/5302) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix for strange TSQL bugs [#5306](https://github.com/sqlfluff/sqlfluff/pull/5306) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Staging PR for #5282 [#5305](https://github.com/sqlfluff/sqlfluff/pull/5305) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Resolve some strange whitespace indentation behaviour [#5292](https://github.com/sqlfluff/sqlfluff/pull/5292) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Simplify `_process_lint_result` [#5304](https://github.com/sqlfluff/sqlfluff/pull/5304) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Performance improvement on segment comparison [#5303](https://github.com/sqlfluff/sqlfluff/pull/5303) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Refactor LT09 [#5299](https://github.com/sqlfluff/sqlfluff/pull/5299) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Change drop function to allow DropBehaviourGrammar with space after function name [#5295](https://github.com/sqlfluff/sqlfluff/pull/5295) [@joaostorrer](https://github.com/joaostorrer)
* Resolve click import options on autocomplete [#5293](https://github.com/sqlfluff/sqlfluff/pull/5293) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Updated docstrings with missing args/returns/etc info, added missing docstrings, minor formatting fixes. [#5278](https://github.com/sqlfluff/sqlfluff/pull/5278) [@freewaydev](https://github.com/freewaydev)
* Use ruff rule I replace isort [#5289](https://github.com/sqlfluff/sqlfluff/pull/5289) [@zhongjiajie](https://github.com/zhongjiajie)
* Snowflake: Parse ALTER DATABASE statement [#5284](https://github.com/sqlfluff/sqlfluff/pull/5284) [@jmks](https://github.com/jmks)
* Snowflake: Parse ALTER ACCOUNT statements [#5283](https://github.com/sqlfluff/sqlfluff/pull/5283) [@jmks](https://github.com/jmks)
* Snowflake: create AlterProcedureStatementSegment [#5291](https://github.com/sqlfluff/sqlfluff/pull/5291) [@moreaupascal56](https://github.com/moreaupascal56)
* Rewrite of matching interface [#5230](https://github.com/sqlfluff/sqlfluff/pull/5230) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Follow noqa in block comments [#5133](https://github.com/sqlfluff/sqlfluff/pull/5133) [@daviewales](https://github.com/daviewales)
* Fix insert on conflict with function in Postgres [#5286](https://github.com/sqlfluff/sqlfluff/pull/5286) [@joaostorrer](https://github.com/joaostorrer)
* Add support for Pivot and Unpivot clauses in Oracle [#5285](https://github.com/sqlfluff/sqlfluff/pull/5285) [@joaostorrer](https://github.com/joaostorrer)
* Adding "create table as" for greenplum dialect [#5173](https://github.com/sqlfluff/sqlfluff/pull/5173) [@bpfaust](https://github.com/bpfaust)
* Update CI to python 3.12 [#5267](https://github.com/sqlfluff/sqlfluff/pull/5267) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake: Add CreateResourceMonitorStatementSegment & AlterResourceMonitorStatementSegment [#5272](https://github.com/sqlfluff/sqlfluff/pull/5272) [@moreaupascal56](https://github.com/moreaupascal56)
* [TSQL] Add create fulltext index statement segment class [#5274](https://github.com/sqlfluff/sqlfluff/pull/5274) [@r-petit](https://github.com/r-petit)
* Snowflake: Add CreateSequenceStatementSegment & AlterSequenceStatementSegment [#5270](https://github.com/sqlfluff/sqlfluff/pull/5270) [@moreaupascal56](https://github.com/moreaupascal56)
* Add CommaSegment to AlterWarehouseStatementSegment SET clause [#5268](https://github.com/sqlfluff/sqlfluff/pull/5268) [@moreaupascal56](https://github.com/moreaupascal56)
* Snowflake: Parse EXECUTE IMMEDIATE clause [#5275](https://github.com/sqlfluff/sqlfluff/pull/5275) [@jmks](https://github.com/jmks)
* TSQL: Add missing `HISTORY_RETENTION_PERIOD` sequence to the table option segment [#5273](https://github.com/sqlfluff/sqlfluff/pull/5273) [@r-petit](https://github.com/r-petit)
* Snowflake: Fix ScalingPolicy and WarehouseType Refs in WarehouseObjectProperties and use ObjectReferenceSegment in AlterWarehouseStatementSegment [#5264](https://github.com/sqlfluff/sqlfluff/pull/5264) [@moreaupascal56](https://github.com/moreaupascal56)
* Finish the removal of `GreedyUntil` [#5263](https://github.com/sqlfluff/sqlfluff/pull/5263) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add support for date operations with intervals in Oracle [#5262](https://github.com/sqlfluff/sqlfluff/pull/5262) [@joaostorrer](https://github.com/joaostorrer)
* Change RawSegment `type` to `instance_types` [#5253](https://github.com/sqlfluff/sqlfluff/pull/5253) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Revise MatchableType -> Matchable [#5252](https://github.com/sqlfluff/sqlfluff/pull/5252) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Unnest fixing and re-address validation triggers [#5249](https://github.com/sqlfluff/sqlfluff/pull/5249) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Resolves #5174: Snowflake alter table constraint [#5247](https://github.com/sqlfluff/sqlfluff/pull/5247) [@andychannery](https://github.com/andychannery)
* Bring together the generic segments [#5243](https://github.com/sqlfluff/sqlfluff/pull/5243) [@alanmcruickshank](https://github.com/alanmcruickshank)
* minor: update docs with correct link to airflow ds_filter [#5244](https://github.com/sqlfluff/sqlfluff/pull/5244) [@jtbg](https://github.com/jtbg)
* #5245 - Snowflake dialect: Adds support for variable definitions in scripting blocks [#5246](https://github.com/sqlfluff/sqlfluff/pull/5246) [@robin-alphasophia](https://github.com/robin-alphasophia)
* Introduce "word" segment [#5234](https://github.com/sqlfluff/sqlfluff/pull/5234) [@alanmcruickshank](https://github.com/alanmcruickshank)
* #5239 Added (basic) support for properly linted Snowflake scripting [#5242](https://github.com/sqlfluff/sqlfluff/pull/5242) [@robin-alphasophia](https://github.com/robin-alphasophia)
* Allow Snowflake pipe integration to be a quoted or unquoted [#5241](https://github.com/sqlfluff/sqlfluff/pull/5241) [@Kylea650](https://github.com/Kylea650)
* Fix LT01 alignment regression #4023 [#5238](https://github.com/sqlfluff/sqlfluff/pull/5238) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add support for oracle non ansi joins [#5231](https://github.com/sqlfluff/sqlfluff/pull/5231) [@joaostorrer](https://github.com/joaostorrer)
* add azure_storage_queue and quoted providers [#5236](https://github.com/sqlfluff/sqlfluff/pull/5236) [@Kylea650](https://github.com/Kylea650)
* Set type automatically within the lexer. [#5232](https://github.com/sqlfluff/sqlfluff/pull/5232) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Resolve #5225: Snowflake unparsable select replace [#5227](https://github.com/sqlfluff/sqlfluff/pull/5227) [@andychannery](https://github.com/andychannery)
* Spark Accessor Grammars [#5226](https://github.com/sqlfluff/sqlfluff/pull/5226) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Test Script Timing [#5228](https://github.com/sqlfluff/sqlfluff/pull/5228) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Unify lexer names and types for brackets [#5229](https://github.com/sqlfluff/sqlfluff/pull/5229) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Resolve #3176: Snowflake unparsable array casting [#5224](https://github.com/sqlfluff/sqlfluff/pull/5224) [@andychannery](https://github.com/andychannery)
* BigQuery system time syntax [#5220](https://github.com/sqlfluff/sqlfluff/pull/5220) [@greg-finley](https://github.com/greg-finley)
* Parser test nits [#5217](https://github.com/sqlfluff/sqlfluff/pull/5217) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Remove `parse_grammar` [#5189](https://github.com/sqlfluff/sqlfluff/pull/5189) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Revise segment whitespace validation [#5194](https://github.com/sqlfluff/sqlfluff/pull/5194) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add support for bpchar datatype in postgres [#5215](https://github.com/sqlfluff/sqlfluff/pull/5215) [@joaostorrer](https://github.com/joaostorrer)
* Resolve #5203: `BaseSegment.copy()` isolation [#5206](https://github.com/sqlfluff/sqlfluff/pull/5206) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Update Materialize Syntax [#5210](https://github.com/sqlfluff/sqlfluff/pull/5210) [@dehume](https://github.com/dehume)
* Validate fix parsing based on match_grammar [#5196](https://github.com/sqlfluff/sqlfluff/pull/5196) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Position assertions in BaseSegment [#5209](https://github.com/sqlfluff/sqlfluff/pull/5209) [@alanmcruickshank](https://github.com/alanmcruickshank)
* MySQL bracketed column constraint [#5208](https://github.com/sqlfluff/sqlfluff/pull/5208) [@greg-finley](https://github.com/greg-finley)
* Dialect spacing & quoting issues [#5205](https://github.com/sqlfluff/sqlfluff/pull/5205) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Update comment workflow again [#5201](https://github.com/sqlfluff/sqlfluff/pull/5201) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Stash PR Number and hydrate later [#5200](https://github.com/sqlfluff/sqlfluff/pull/5200) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix API issues in github comment action [#5199](https://github.com/sqlfluff/sqlfluff/pull/5199) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Consistency check in root parse [#5191](https://github.com/sqlfluff/sqlfluff/pull/5191) [@alanmcruickshank](https://github.com/alanmcruickshank)
* PR Comment action [#5192](https://github.com/sqlfluff/sqlfluff/pull/5192) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Cache python dependencies in GHA [#5193](https://github.com/sqlfluff/sqlfluff/pull/5193) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add support for create server, create user mapping and import foreign schema in postgres [#5185](https://github.com/sqlfluff/sqlfluff/pull/5185) [@joaostorrer](https://github.com/joaostorrer)
* Terminators on `Anything()` + Strip _most_ of the other `parse_grammar` [#5186](https://github.com/sqlfluff/sqlfluff/pull/5186) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Parse modes for `AnyNumberOf` [#5187](https://github.com/sqlfluff/sqlfluff/pull/5187) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Introduce `parse_mode` and remove `StartsWith` & `EphemeralSegment`. [#5167](https://github.com/sqlfluff/sqlfluff/pull/5167) [@alanmcruickshank](https://github.com/alanmcruickshank)


## New Contributors
* [@dehume](https://github.com/dehume) made their first contribution in [#5210](https://github.com/sqlfluff/sqlfluff/pull/5210)
* [@andychannery](https://github.com/andychannery) made their first contribution in [#5224](https://github.com/sqlfluff/sqlfluff/pull/5224)
* [@Kylea650](https://github.com/Kylea650) made their first contribution in [#5236](https://github.com/sqlfluff/sqlfluff/pull/5236)
* [@robin-alphasophia](https://github.com/robin-alphasophia) made their first contribution in [#5242](https://github.com/sqlfluff/sqlfluff/pull/5242)
* [@jtbg](https://github.com/jtbg) made their first contribution in [#5244](https://github.com/sqlfluff/sqlfluff/pull/5244)
* [@r-petit](https://github.com/r-petit) made their first contribution in [#5273](https://github.com/sqlfluff/sqlfluff/pull/5273)
* [@bpfaust](https://github.com/bpfaust) made their first contribution in [#5173](https://github.com/sqlfluff/sqlfluff/pull/5173)
* [@freewaydev](https://github.com/freewaydev) made their first contribution in [#5278](https://github.com/sqlfluff/sqlfluff/pull/5278)
* [@abdel](https://github.com/abdel) made their first contribution in [#5307](https://github.com/sqlfluff/sqlfluff/pull/5307)

## [2.3.2] - 2023-09-10

## Highlights

Much of this release is internal optimisations and refactoring. We're in the
process of upgrading some quite old code in the parser, most of which should
not be visible to end users (apart from perhaps some performance improvements!).

This release also allows missing template variables in the placeholder templater
to be automatically filled with the name of the variable rather than raising
an error (see: [#5101](https://github.com/sqlfluff/sqlfluff/pull/5101)).

Beyond that this includes some dialect improvements for DuckDB, SparkSQL,
Snowflake, Redshift & Postgres.

Thanks particularly to [@shyaginuma](https://github.com/shyaginuma), [@Fullcure3](https://github.com/Fullcure3),
[@adilkhanekt](https://github.com/adilkhanekt) & [@pilou-komoot](https://github.com/pilou-komoot)
who made their first contributions as part of this release. 🎉🎉🎉

## What’s Changed

* Allow not specifying parameters names when using placeholder templater [#5101](https://github.com/sqlfluff/sqlfluff/pull/5101) [@shyaginuma](https://github.com/shyaginuma)
* Update coverage job to run in the right conditions [#5183](https://github.com/sqlfluff/sqlfluff/pull/5183) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Duckdb: UNION BY NAME [#5176](https://github.com/sqlfluff/sqlfluff/pull/5176) [@greg-finley](https://github.com/greg-finley)
* Output coverage report direct to PR [#5180](https://github.com/sqlfluff/sqlfluff/pull/5180) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Upgrades to the parse fixture generation script [#5182](https://github.com/sqlfluff/sqlfluff/pull/5182) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Refactor of Sequence match [#5177](https://github.com/sqlfluff/sqlfluff/pull/5177) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Simplify Greedy Match [#5178](https://github.com/sqlfluff/sqlfluff/pull/5178) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Quality of life improvements on parse fixture script [#5179](https://github.com/sqlfluff/sqlfluff/pull/5179) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Lift and shift matching algorithms [#5170](https://github.com/sqlfluff/sqlfluff/pull/5170) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Capitalise boolean values in example configs, for consistency [#5175](https://github.com/sqlfluff/sqlfluff/pull/5175) [@pilou-komoot](https://github.com/pilou-komoot)
* Pull terminator setting up into the base grammar [#5172](https://github.com/sqlfluff/sqlfluff/pull/5172) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Flip the if in sequence and un-nest [#5171](https://github.com/sqlfluff/sqlfluff/pull/5171) [@alanmcruickshank](https://github.com/alanmcruickshank)
* SparkSQL: Support CACHE TABLE without query [#5165](https://github.com/sqlfluff/sqlfluff/pull/5165) [@reata](https://github.com/reata)
* Remove configurable `enforce_whitespace_preceding_terminator` [#5162](https://github.com/sqlfluff/sqlfluff/pull/5162) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Adding optional sequence block for columns parsing in Snowflake external tables [#5157](https://github.com/sqlfluff/sqlfluff/pull/5157) [@adilkhanekt](https://github.com/adilkhanekt)
* SparkSQL: Support ALTER TABLE SET LOCATION without partition spec [#5168](https://github.com/sqlfluff/sqlfluff/pull/5168) [@reata](https://github.com/reata)
* Tighten terminators on `Delimited` [#5161](https://github.com/sqlfluff/sqlfluff/pull/5161) [@alanmcruickshank](https://github.com/alanmcruickshank)
* `terminator` > `terminators` on StartsWith [#5152](https://github.com/sqlfluff/sqlfluff/pull/5152) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Redshift: Support SELECT INTO [#5159](https://github.com/sqlfluff/sqlfluff/pull/5159) [@reata](https://github.com/reata)
* Duckdb: Integer division [#5154](https://github.com/sqlfluff/sqlfluff/pull/5154) [@greg-finley](https://github.com/greg-finley)
* `terminator` > `terminators` on Delimited grammar [#5150](https://github.com/sqlfluff/sqlfluff/pull/5150) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Tests for unparsable sections [#5149](https://github.com/sqlfluff/sqlfluff/pull/5149) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Un-nest the delimited match method [#5147](https://github.com/sqlfluff/sqlfluff/pull/5147) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Grammar .copy() assert no unexpected kwargs [#5148](https://github.com/sqlfluff/sqlfluff/pull/5148) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Postgres: CLUSTER [#5146](https://github.com/sqlfluff/sqlfluff/pull/5146) [@greg-finley](https://github.com/greg-finley)
* Postgres alter policy [#5138](https://github.com/sqlfluff/sqlfluff/pull/5138) [@Fullcure3](https://github.com/Fullcure3)


## New Contributors
* [@Fullcure3](https://github.com/Fullcure3) made their first contribution in [#5138](https://github.com/sqlfluff/sqlfluff/pull/5138)
* [@adilkhanekt](https://github.com/adilkhanekt) made their first contribution in [#5157](https://github.com/sqlfluff/sqlfluff/pull/5157)
* [@pilou-komoot](https://github.com/pilou-komoot) made their first contribution in [#5175](https://github.com/sqlfluff/sqlfluff/pull/5175)
* [@shyaginuma](https://github.com/shyaginuma) made their first contribution in [#5101](https://github.com/sqlfluff/sqlfluff/pull/5101)

## [2.3.1] - 2023-08-29

## Highlights

This release is primarily a performance release, with most major changes
aimed at the linting and fixing phases of operation. Most of the longest
duration rules (excepting the layout rules) should see noticeable speed
improvements.

Alongside those changes, there are a selection of bugfixes and dialect
improvements for Oracle, PostgreSQL, Snowflake & TSQL.

## What’s Changed

* Postgres: Update returning with alias [#5137](https://github.com/sqlfluff/sqlfluff/pull/5137) [@greg-finley](https://github.com/greg-finley)
* Reduce copying on  _position_segments (improves `fix`) [#5119](https://github.com/sqlfluff/sqlfluff/pull/5119) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Import rationalisation [#5135](https://github.com/sqlfluff/sqlfluff/pull/5135) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Select Crawler Refactor: Part 3 [#5115](https://github.com/sqlfluff/sqlfluff/pull/5115) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add support for comparison operators with space in Oracle [#5132](https://github.com/sqlfluff/sqlfluff/pull/5132) [@joaostorrer](https://github.com/joaostorrer)
* Snowflake support for bracketed query after `EXCEPT` [#5126](https://github.com/sqlfluff/sqlfluff/pull/5126) [@ulixius9](https://github.com/ulixius9)
* Treatment of null literals. #5099 [#5125](https://github.com/sqlfluff/sqlfluff/pull/5125) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Allow double-quoted parameters in create procedure [#5131](https://github.com/sqlfluff/sqlfluff/pull/5131) [@greg-finley](https://github.com/greg-finley)
* Fix coverage & mypy [#5134](https://github.com/sqlfluff/sqlfluff/pull/5134) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Ensure Unparsable can be given position. [#5117](https://github.com/sqlfluff/sqlfluff/pull/5117) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Reduce copying in LintFix instantiation [#5118](https://github.com/sqlfluff/sqlfluff/pull/5118) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Optimise crawl behaviour of JJ01 [#5116](https://github.com/sqlfluff/sqlfluff/pull/5116) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Simplify rules with improvement to SegmentSeeker [#5113](https://github.com/sqlfluff/sqlfluff/pull/5113) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Refactor AM07 [#5112](https://github.com/sqlfluff/sqlfluff/pull/5112) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Select Crawler Refactor: Part 2 [#5110](https://github.com/sqlfluff/sqlfluff/pull/5110) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add support to Hierarchical Queries in Oracle [#5108](https://github.com/sqlfluff/sqlfluff/pull/5108) [@joaostorrer](https://github.com/joaostorrer)
* ✅ Strict MyPy for sqlfluff.core.parser [#5107](https://github.com/sqlfluff/sqlfluff/pull/5107) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Free up pydocstyle again [#5109](https://github.com/sqlfluff/sqlfluff/pull/5109) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Postgres: Allow CREATE TABLE INHERITS with no new columns [#5100](https://github.com/sqlfluff/sqlfluff/pull/5100) [@greg-finley](https://github.com/greg-finley)
* Strict mypy in parser.segments [#5094](https://github.com/sqlfluff/sqlfluff/pull/5094) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Select Crawler Refactor: Part 1 [#5104](https://github.com/sqlfluff/sqlfluff/pull/5104) [@alanmcruickshank](https://github.com/alanmcruickshank)
* RF01 & recursive_crawl improvements [#5102](https://github.com/sqlfluff/sqlfluff/pull/5102) [@alanmcruickshank](https://github.com/alanmcruickshank)
* fix new more restrictive tox [#5103](https://github.com/sqlfluff/sqlfluff/pull/5103) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Make Day as Non Reserved Keyword [#5062](https://github.com/sqlfluff/sqlfluff/pull/5062) [@ulixius9](https://github.com/ulixius9)

## [2.3.0] - 2023-08-14

## Highlights

This release brings one new dialect, two new rules and some changes to the CLI:
- We now support the [trino](https://trino.io/) dialect. This is a first version of
  support, so do post any issues on GitHub in the usual way. This was also the first
  contribution to the project from [@efung](https://github.com/efung) 🏆.
- `ST09` / `structure.join_condition_order`: Which checks whether tables referenced
  in `JOIN` clauses are referenced in the order of their definition. By default
  this means that in the `ON` clause, the column referencing the table in the
  `FROM` clause should come before the column referencing the table in the `JOIN`
  clause (e.g. `... FROM a JOIN b on a.c = b.c`). This rule was also the first
  contribution to the project from [@thibonacci](https://github.com/thibonacci) 🏆.
- `AL08` / `aliasing.unique.column`: Which checks that column aliases and names
  are not repeated within the same `SELECT` clause. This is normally an error
  as it implies the same column has been imported twice, or that two expressions
  have been given the same alias.
- The `--profiler` option on `sqlfluff parse` has been removed. It was only
  present on the `parse` command and not `lint` or `fix`, and it is just as simple
  to invoke the python `cProfiler` directly.
- The `--recurse` cli option and `sqlfluff.recurse` configuration option have
  both been removed. They both existed purely for debugging the parser, and were
  never used in a production setting. The improvement in other debugging messages
  when unparsable sections are found means that this option is no longer necessary.

Along side these more significant changes this also includes:
- Performance optimisations for `AL04`, `AL05`, `AM04`, `RF01` & `ST05` which
  cumulatively may save up to 30% on the total time spend in the linting phase
  for some projects.
- Dialect improvements for Oracle & TSQL.

## What’s Changed

* Remove IdentitySet [#5093](https://github.com/sqlfluff/sqlfluff/pull/5093) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Stricter typing in smaller sqlfluff.core.parser [#5088](https://github.com/sqlfluff/sqlfluff/pull/5088) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Preliminary support of Trino dialect [#4913](https://github.com/sqlfluff/sqlfluff/pull/4913) [@efung](https://github.com/efung)
* Rename ST09 [#5091](https://github.com/sqlfluff/sqlfluff/pull/5091) [@alanmcruickshank](https://github.com/alanmcruickshank)
* TSQL: Fix Clustered Index asc/desc [#5090](https://github.com/sqlfluff/sqlfluff/pull/5090) [@greg-finley](https://github.com/greg-finley)
* Parent references and more efficient path_to [#5076](https://github.com/sqlfluff/sqlfluff/pull/5076) [@alanmcruickshank](https://github.com/alanmcruickshank)
* New Rule: AL08 - column aliases must be unique [#5079](https://github.com/sqlfluff/sqlfluff/pull/5079) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add support for fetch first row(s) only in Oracle [#5089](https://github.com/sqlfluff/sqlfluff/pull/5089) [@joaostorrer](https://github.com/joaostorrer)
* Fix bug around quoted identifiers for ST09 [#5087](https://github.com/sqlfluff/sqlfluff/pull/5087) [@thibonacci](https://github.com/thibonacci)
* Add strict typing to the templating tracer [#5085](https://github.com/sqlfluff/sqlfluff/pull/5085) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Remove recurse config [#5065](https://github.com/sqlfluff/sqlfluff/pull/5065) [@alanmcruickshank](https://github.com/alanmcruickshank)
* ✅ Strictly type dialect [#5067](https://github.com/sqlfluff/sqlfluff/pull/5067) [@pwildenhain](https://github.com/pwildenhain)
* Add new rule ST09: Joins should list the table referenced earlier (default)/later first [#4974](https://github.com/sqlfluff/sqlfluff/pull/4974) [@thibonacci](https://github.com/thibonacci)
* Remove the internal cProfiler option [#5081](https://github.com/sqlfluff/sqlfluff/pull/5081) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Optimisation on select analysis [#5082](https://github.com/sqlfluff/sqlfluff/pull/5082) [@alanmcruickshank](https://github.com/alanmcruickshank)


## New Contributors
* [@thibonacci](https://github.com/thibonacci) made their first contribution in [#4974](https://github.com/sqlfluff/sqlfluff/pull/4974)
* [@efung](https://github.com/efung) made their first contribution in [#4913](https://github.com/sqlfluff/sqlfluff/pull/4913)

## [2.2.1] - 2023-08-09

## Highlights

This is primarily a bugfix release for 2.2.0 which introduced
a bug in the `exit_code` returned by linting commands which ignored errors
while setting `processes > 1`.

In addition to that this release introduces bugfixes for:
- Errors raised by two specific `dbt` exceptions.
- Issues with unwanted logging output when using `-f yaml` or `-f json`
  alongside the `dbt` templater.

This also introduces dialect improvements for Oracle and for `LIMIT` clauses.

Thanks also to [@adityapat3l](https://github.com/adityapat3l) who made their
first contribution as part of this release! 🎉🎉🎉

## What’s Changed

* Split apart the grammar tests [#5078](https://github.com/sqlfluff/sqlfluff/pull/5078) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Resolve pickling of errors #5066 [#5074](https://github.com/sqlfluff/sqlfluff/pull/5074) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Better context based tracking [#5064](https://github.com/sqlfluff/sqlfluff/pull/5064) [@alanmcruickshank](https://github.com/alanmcruickshank)
* fixing limit handling for bracketed arithmathic operations [#5068](https://github.com/sqlfluff/sqlfluff/pull/5068) [@adityapat3l](https://github.com/adityapat3l)
* Never run in multiprocessing mode with only 1 file. [#5071](https://github.com/sqlfluff/sqlfluff/pull/5071) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add dbt 1.6 tests [#5073](https://github.com/sqlfluff/sqlfluff/pull/5073) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Handle two kinds of dbt errors more gracefully [#5072](https://github.com/sqlfluff/sqlfluff/pull/5072) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Try to silence dbt logging #5054 [#5070](https://github.com/sqlfluff/sqlfluff/pull/5070) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Move `_prune_options` within `_longest_trimmed_match`. [#5063](https://github.com/sqlfluff/sqlfluff/pull/5063) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix issue 4998 - Add backup and auto refresh grammar to redshift materialized view [#5060](https://github.com/sqlfluff/sqlfluff/pull/5060) [@adityapat3l](https://github.com/adityapat3l)
* Add mypy strict typing for sqlfluff.core.rules [#5048](https://github.com/sqlfluff/sqlfluff/pull/5048) [@pwildenhain](https://github.com/pwildenhain)
* :arrow_up: Bump mypy version in pre-commit [#5055](https://github.com/sqlfluff/sqlfluff/pull/5055) [@pwildenhain](https://github.com/pwildenhain)
* Add SQL Plus bind variable support (Oracle) [#5053](https://github.com/sqlfluff/sqlfluff/pull/5053) [@joaostorrer](https://github.com/joaostorrer)

## New Contributors

* [@adityapat3l](https://github.com/adityapat3l) made their first contribution in [#5060](https://github.com/sqlfluff/sqlfluff/pull/5060)

## [2.2.0] - 2023-08-04

## Highlights

This release changes some of the interfaces between SQLFluff core and
our plugin ecosystem. The only *breaking* change is in the interface
between SQLFluff and *templater* plugins (which are not common in the
ecosystem, hence why this is only a minor and not a major release).

For all plugins, we also recommend a different structure for their
imports (especially for rule plugins which are more common in the
ecosystem) - for performance and stability reasons. Some users had
been experiencing very long import times with previous releases as
a result of the layout of plugin imports. Users with affected plugins
will begin to see a warning from this release onward, which can be
resolved for their plugin by updating to a new version of that plugin
which follows the guidelines.

For more details (especially if you're a plugin maintainer) see our
[release notes](https://docs.sqlfluff.com/en/latest/releasenotes.html).

Additionally this release includes:
- Some internal performance gains which may cumulatively save
  roughly 10% of the time spent in the parsing phase of larger files.
- Improvements to the Simple API, including the ability to pass in
  a `FluffConfig` object directly, and better support for parsing
  config files directly from strings (see
  [the included example](examples/05_simple_api_config.py)).
- A bugfix for `AM06`.
- A new `--warn-unused-ignores` CLI option (and corresponding config
  setting) to allow warnings to be shown if any `noqa` comments in
  SQL files are unused.
- Improvements to Redshift, Oracle, Clickhouse, Materialize &
  MySQL dialects.
- A selection of internal improvements, documentation and type hints.

Thanks also to [@kaiyannameighu](https://github.com/kaiyannameighu),
[@josef-v](https://github.com/josef-v),
[@aglebov](https://github.com/aglebov) &
[@joaostorrer](https://github.com/joaostorrer) who made their first
contributions as part of this release! 🎉🎉🎉

## What’s Changed

* Mypy: Ephemeral + Tuple Return on .parse() [#5044](https://github.com/sqlfluff/sqlfluff/pull/5044) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add support to oracle's global and private temporary tables [#5039](https://github.com/sqlfluff/sqlfluff/pull/5039) [@joaostorrer](https://github.com/joaostorrer)
* Redshift-dialect: Support GRANT USAGE ON DATASHARE [#5007](https://github.com/sqlfluff/sqlfluff/pull/5007) [@josef-v](https://github.com/josef-v)
* :white_check_mark: Add strict typing for errors module [#5047](https://github.com/sqlfluff/sqlfluff/pull/5047) [@pwildenhain](https://github.com/pwildenhain)
* Less copying in the ParseContext [#5046](https://github.com/sqlfluff/sqlfluff/pull/5046) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Adding support to use `ADD COLUMN IF NOT EXISTS` syntax on `ALTER TABLE` [#5035](https://github.com/sqlfluff/sqlfluff/pull/5035) [@wfelipew](https://github.com/wfelipew)
* Closes #4815 [#5042](https://github.com/sqlfluff/sqlfluff/pull/5042) [@joaostorrer](https://github.com/joaostorrer)
* Fix for multiprocessing warnings. [#5032](https://github.com/sqlfluff/sqlfluff/pull/5032) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Mypy gain: Remove unnecessary tuple construction in MatchResult [#5045](https://github.com/sqlfluff/sqlfluff/pull/5045) [@alanmcruickshank](https://github.com/alanmcruickshank)
* mypy strict in config [#5036](https://github.com/sqlfluff/sqlfluff/pull/5036) [@pwildenhain](https://github.com/pwildenhain)
* strict mypy: match_wrapper & match_logging [#5033](https://github.com/sqlfluff/sqlfluff/pull/5033) [@alanmcruickshank](https://github.com/alanmcruickshank)
* MyPy on errors, helpers, markers & context + remove ParseContext.denylist [#5030](https://github.com/sqlfluff/sqlfluff/pull/5030) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Warn on unused `noqa` directives [#5029](https://github.com/sqlfluff/sqlfluff/pull/5029) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Even more mypy strict [#5023](https://github.com/sqlfluff/sqlfluff/pull/5023) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Handle windows paths better in config files. [#5022](https://github.com/sqlfluff/sqlfluff/pull/5022) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix for parsing of Oracle functions with named arguments [#5027](https://github.com/sqlfluff/sqlfluff/pull/5027) [@joaostorrer](https://github.com/joaostorrer)
* DOC: Fix .sqlfluff example in Getting Started [#5026](https://github.com/sqlfluff/sqlfluff/pull/5026) [@aglebov](https://github.com/aglebov)
* Fix: Add exception to the warning & config for the BaseRule. [#5025](https://github.com/sqlfluff/sqlfluff/pull/5025) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Move from `make_template` to `render_func` in jinja and dbt [#4942](https://github.com/sqlfluff/sqlfluff/pull/4942) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Streamline imports to reduce initial load times #4917 [#5020](https://github.com/sqlfluff/sqlfluff/pull/5020) [@alanmcruickshank](https://github.com/alanmcruickshank)
* More mypy strict [#5019](https://github.com/sqlfluff/sqlfluff/pull/5019) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Simple API config and examples [#5018](https://github.com/sqlfluff/sqlfluff/pull/5018) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix some new linting issues [#5021](https://github.com/sqlfluff/sqlfluff/pull/5021) [@alanmcruickshank](https://github.com/alanmcruickshank)
* A step towards mypy strict [#5014](https://github.com/sqlfluff/sqlfluff/pull/5014) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Materialize: Make RETURNING a reserved keyword [#5017](https://github.com/sqlfluff/sqlfluff/pull/5017) [@bobbyiliev](https://github.com/bobbyiliev)
* Config from string and load default_config as resource [#5012](https://github.com/sqlfluff/sqlfluff/pull/5012) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Documentation for the test suite (#2180) [#5011](https://github.com/sqlfluff/sqlfluff/pull/5011) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add support to oracle's listagg function [#4999](https://github.com/sqlfluff/sqlfluff/pull/4999) [@joaostorrer](https://github.com/joaostorrer)
* Assorted typehints [#5013](https://github.com/sqlfluff/sqlfluff/pull/5013) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Refactor: Extract noqa methods and tests. [#5010](https://github.com/sqlfluff/sqlfluff/pull/5010) [@alanmcruickshank](https://github.com/alanmcruickshank)
* AM06 to ignore aggregate ORDER BY clauses [#5008](https://github.com/sqlfluff/sqlfluff/pull/5008) [@tunetheweb](https://github.com/tunetheweb)
* Bugfix: Treat Function name properly in grants [#5006](https://github.com/sqlfluff/sqlfluff/pull/5006) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Redshift: Add Qualify Clause [#5002](https://github.com/sqlfluff/sqlfluff/pull/5002) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Clickhouse Dialect - Support Dollar Quoted Literals [#5003](https://github.com/sqlfluff/sqlfluff/pull/5003) [@kaiyannameighu](https://github.com/kaiyannameighu)


## New Contributors
* [@kaiyannameighu](https://github.com/kaiyannameighu) made their first contribution in [#5003](https://github.com/sqlfluff/sqlfluff/pull/5003)
* [@joaostorrer](https://github.com/joaostorrer) made their first contribution in [#4999](https://github.com/sqlfluff/sqlfluff/pull/4999)
* [@aglebov](https://github.com/aglebov) made their first contribution in [#5026](https://github.com/sqlfluff/sqlfluff/pull/5026)
* [@josef-v](https://github.com/josef-v) made their first contribution in [#5007](https://github.com/sqlfluff/sqlfluff/pull/5007)

## [2.1.4] - 2023-07-25

## Highlights

This release brings some meaningful performance improvements to the parsing of
complex SQL statements. In files with deeply nested expressions, we have seen
up to a 50% reduction on time spent in the parsing phase. These changes are all
internal optimisations and have minimal implications for the parser. In a few
isolated cases they did highlight inconsistencies in the parsing of literals
and so if your use case relies on the specific structure of literal and
expression parsing you may find some small differences in how some expressions
are parsed.

Additionally this release brings new validation steps to configuration.
Layout configuration is now validated on load (and so users with invalid
layout configurations may see some of these being caught now) and inline
configuration statements in files are also now validated for both their
layout rules and for any removed or deprecated settings.

On top of both we've seen dialect improvements to Databricks, PostgreSQL,
BigQuery, Snowflake & Athena.

## What’s Changed

* Databricks set time zone [#5000](https://github.com/sqlfluff/sqlfluff/pull/5000) [@greg-finley](https://github.com/greg-finley)
* Terminator inheritance [#4981](https://github.com/sqlfluff/sqlfluff/pull/4981) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Reduce copying in the parse phase [#4988](https://github.com/sqlfluff/sqlfluff/pull/4988) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Validate layout configs #4578 [#4997](https://github.com/sqlfluff/sqlfluff/pull/4997) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix handling of keywords for roles in ALTER ROLE statement [#4994](https://github.com/sqlfluff/sqlfluff/pull/4994) [@anzelpwj](https://github.com/anzelpwj)
* BigQuery: fixes parse error on some literals with data type and quoted [#4992](https://github.com/sqlfluff/sqlfluff/pull/4992) [@yoichi](https://github.com/yoichi)
* Correct Snowflake `CROSS JOIN` syntax [#4996](https://github.com/sqlfluff/sqlfluff/pull/4996) [@tunetheweb](https://github.com/tunetheweb)
* Remove broken 'fork me' banner from docs [#4989](https://github.com/sqlfluff/sqlfluff/pull/4989) [@greg-finley](https://github.com/greg-finley)
* feat: support athena optional WITH ORDINALITY post UNNEST function [#4991](https://github.com/sqlfluff/sqlfluff/pull/4991) [@reata](https://github.com/reata)

## [2.1.3] - 2023-07-19

## Highlights

This release is a fairly standard incremental release. Highlights include bugfixes
to `RF05` and dialect improvements to Snowflake, Teradata, MySQL, TSQL, SparkSQL & Postgres.

Internally, the last few weeks have brought several improvements to developer tooling.

We've also moved over to GitHub sponsorships - so if you previously used the old
flattr link, you can find our new profile page at https://github.com/sponsors/sqlfluff.

## What’s Changed

* Add the which dbt flag to DbtConfigArgs with default as "compile" [#4982](https://github.com/sqlfluff/sqlfluff/pull/4982) [@moreaupascal56](https://github.com/moreaupascal56)
* feat: support tsql COPY INTO [#4985](https://github.com/sqlfluff/sqlfluff/pull/4985) [@reata](https://github.com/reata)
* fix: sparksql lateral view parse tree for multiple column alias [#4980](https://github.com/sqlfluff/sqlfluff/pull/4980) [@reata](https://github.com/reata)
* Revert "Ignore click mypy issues" [#4967](https://github.com/sqlfluff/sqlfluff/pull/4967) [@greg-finley](https://github.com/greg-finley)
* Snowflake: Parse column named cross [#4975](https://github.com/sqlfluff/sqlfluff/pull/4975) [@greg-finley](https://github.com/greg-finley)
* Snowflake: Group by all [#4976](https://github.com/sqlfluff/sqlfluff/pull/4976) [@greg-finley](https://github.com/greg-finley)
* Update funding yaml to use github sponsors [#4973](https://github.com/sqlfluff/sqlfluff/pull/4973) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Added DEL keyword [#4962](https://github.com/sqlfluff/sqlfluff/pull/4962) [@dflem97](https://github.com/dflem97)
* Remove mypy ignores [#4972](https://github.com/sqlfluff/sqlfluff/pull/4972) [@greg-finley](https://github.com/greg-finley)
* Allow running one rule test locally [#4963](https://github.com/sqlfluff/sqlfluff/pull/4963) [@greg-finley](https://github.com/greg-finley)
* Postgres support underscore array data type syntax [#4959](https://github.com/sqlfluff/sqlfluff/pull/4959) [@greg-finley](https://github.com/greg-finley)
* Bump issue-labeler [#4958](https://github.com/sqlfluff/sqlfluff/pull/4958) [@greg-finley](https://github.com/greg-finley)
* Standardize test fixture names [#4955](https://github.com/sqlfluff/sqlfluff/pull/4955) [@greg-finley](https://github.com/greg-finley)
* RF05 BigQuery empty identifier bug [#4953](https://github.com/sqlfluff/sqlfluff/pull/4953) [@keitherskine](https://github.com/keitherskine)
* New GitHub issue labeler library [#4952](https://github.com/sqlfluff/sqlfluff/pull/4952) [@greg-finley](https://github.com/greg-finley)
* Ignore click mypy issues [#4954](https://github.com/sqlfluff/sqlfluff/pull/4954) [@greg-finley](https://github.com/greg-finley)
* MySQL: Rename index [#4950](https://github.com/sqlfluff/sqlfluff/pull/4950) [@greg-finley](https://github.com/greg-finley)
* Adding support to ALTER TABLE with RENAME COLUMN on MySQL dialect [#4948](https://github.com/sqlfluff/sqlfluff/pull/4948) [@jrballot](https://github.com/jrballot)


## New Contributors
* [@jrballot](https://github.com/jrballot) made their first contribution in [#4948](https://github.com/sqlfluff/sqlfluff/pull/4948)
* [@keitherskine](https://github.com/keitherskine) made their first contribution in [#4953](https://github.com/sqlfluff/sqlfluff/pull/4953)
* [@reata](https://github.com/reata) made their first contribution in [#4980](https://github.com/sqlfluff/sqlfluff/pull/4980)

## [2.1.2] - 2023-07-03

## Highlights

This release resolves compatibility issues with a set of `dbt-core` versions.
- `dbt-core` 1.5.2 onwards is now properly supported.
- support for `dbt-core` 1.1 to 1.4 has now been re-enabled after
  support had to be abandoned a few releases ago.

NOTE: We cannot guarantee that SQLFluff will always continue to remain
compatible with all dbt versions, particularly as the folks at dbt-labs
have often backported breaking changes to their internal APIs to previous
versions of `dbt-core`. This release does at least bring more extensive
internal testing to catch when this does occur to allow our community
to react.

This release fixes also resolves a potential security issue for when
using external libraries (and the `library_path` config setting),
and also contains various dialect improvements.

## What’s Changed

* docs(templater): Add documentation for `SQLFLUFF_JINJA_FILTERS` [#4932](https://github.com/sqlfluff/sqlfluff/pull/4932) [@dmohns](https://github.com/dmohns)
* Re-enable dbt 1.1 & 1.2 [#4944](https://github.com/sqlfluff/sqlfluff/pull/4944) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Re-enable dbt 1.4 & 1.3 [#4941](https://github.com/sqlfluff/sqlfluff/pull/4941) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix compatibility with dbt 1.5.2+ [#4939](https://github.com/sqlfluff/sqlfluff/pull/4939) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Security option for library path [#4925](https://github.com/sqlfluff/sqlfluff/pull/4925) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Remove extra code escapes from release notes docs [#4921](https://github.com/sqlfluff/sqlfluff/pull/4921) [@tunetheweb](https://github.com/tunetheweb)
* Postgres frame_clause quoted interval [#4915](https://github.com/sqlfluff/sqlfluff/pull/4915) [@greg-finley](https://github.com/greg-finley)
* Snowflake: CREATE TAG [#4914](https://github.com/sqlfluff/sqlfluff/pull/4914) [@greg-finley](https://github.com/greg-finley)
* TSQL: support for `DROP EXTERNAL TABLE` [#4919](https://github.com/sqlfluff/sqlfluff/pull/4919) [@keen85](https://github.com/keen85)
* fix(dialect-clickhouse): Support create database [#4620](https://github.com/sqlfluff/sqlfluff/pull/4620) [@germainlefebvre4](https://github.com/germainlefebvre4)
* Snowflake: Actualize the CreateProcedureStatementSegment and CreateFunctionStatementSegment [#4908](https://github.com/sqlfluff/sqlfluff/pull/4908) [@moreaupascal56](https://github.com/moreaupascal56)
* Oracle: Add support for `$` and `#`  in identifier [#4903](https://github.com/sqlfluff/sqlfluff/pull/4903) [@ulixius9](https://github.com/ulixius9)
* docs(templater): Refactor templater configuration docs [#4835](https://github.com/sqlfluff/sqlfluff/pull/4835) [@dmohns](https://github.com/dmohns)
* Handle brackets in from clause with joins [#4890](https://github.com/sqlfluff/sqlfluff/pull/4890) [@ulixius9](https://github.com/ulixius9)
* Postgres: Add support for dollar literal & mark collation as non-reserved [#4883](https://github.com/sqlfluff/sqlfluff/pull/4883) [@ulixius9](https://github.com/ulixius9)
* MySQL: ON UPDATE NOW [#4898](https://github.com/sqlfluff/sqlfluff/pull/4898) [@greg-finley](https://github.com/greg-finley)
* Support ROLLUP/CUBE in AM06 [#4892](https://github.com/sqlfluff/sqlfluff/pull/4892) [@tunetheweb](https://github.com/tunetheweb)

## [2.1.1] - 2023-05-25

## Highlights

This releases fixes a compatibility issue with the latest version of dbt. It also ships various dialect improvements.

## What’s Changed

* profiles dir env var or default [#4886](https://github.com/sqlfluff/sqlfluff/pull/4886) [@JasonGluck](https://github.com/JasonGluck)
* Bigquery: Allow empty `struct` in `TO_JSON` [#4879](https://github.com/sqlfluff/sqlfluff/pull/4879) [@dimitris-flyr](https://github.com/dimitris-flyr)
* Set type of ARRAY function for BigQuery [#4880](https://github.com/sqlfluff/sqlfluff/pull/4880) [@tunetheweb](https://github.com/tunetheweb)
* Full athena SHOW coverage [#4876](https://github.com/sqlfluff/sqlfluff/pull/4876) [@dogversioning](https://github.com/dogversioning)
* Sparksql add star support in multiparameter functions [#4874](https://github.com/sqlfluff/sqlfluff/pull/4874) [@spex66](https://github.com/spex66)
* Oracle create view with EDITIONING & FORCE [#4872](https://github.com/sqlfluff/sqlfluff/pull/4872) [@ulixius9](https://github.com/ulixius9)
* Fixes pip installation link on Getting Started [#4867](https://github.com/sqlfluff/sqlfluff/pull/4867) [@segoldma](https://github.com/segoldma)
* Athena: add "weird" test cases for `group by` [#4869](https://github.com/sqlfluff/sqlfluff/pull/4869) [@KulykDmytro](https://github.com/KulykDmytro)
* Athena: add support for `CUBE` `ROLLUP` `GROUPING SETS` [#4862](https://github.com/sqlfluff/sqlfluff/pull/4862) [@KulykDmytro](https://github.com/KulykDmytro)
* Add show tables/views to athena [#4854](https://github.com/sqlfluff/sqlfluff/pull/4854) [@dogversioning](https://github.com/dogversioning)
* Adding support for NOCOPY and INSTANT algorithm on CREATE INDEX on MySQL dialect [#4865](https://github.com/sqlfluff/sqlfluff/pull/4865) [@wfelipew](https://github.com/wfelipew)
* Add link to Trino keywords (Athena v3) [#4858](https://github.com/sqlfluff/sqlfluff/pull/4858) [@KulykDmytro](https://github.com/KulykDmytro)
* TSQL: Create Role Authorization [#4852](https://github.com/sqlfluff/sqlfluff/pull/4852) [@greg-finley](https://github.com/greg-finley)
* TSQL: DEADLOCK_PRIORITY [#4853](https://github.com/sqlfluff/sqlfluff/pull/4853) [@greg-finley](https://github.com/greg-finley)
* fix(dialect-clickhouse): Support SYSTEM queries [#4625](https://github.com/sqlfluff/sqlfluff/pull/4625) [@germainlefebvre4](https://github.com/germainlefebvre4)
* Fix #4807: LT02 & LT12 issues with empty files. [#4834](https://github.com/sqlfluff/sqlfluff/pull/4834) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Sqlite: COLLATE column constraint [#4845](https://github.com/sqlfluff/sqlfluff/pull/4845) [@greg-finley](https://github.com/greg-finley)
* Hive: Support REGEXP and IREGEXP [#4846](https://github.com/sqlfluff/sqlfluff/pull/4846) [@greg-finley](https://github.com/greg-finley)

## New Contributors

* [@dogversioning](https://github.com/dogversioning) made their first contribution in [#4854](https://github.com/sqlfluff/sqlfluff/pull/4854)
* [@segoldma](https://github.com/segoldma) made their first contribution in [#4867](https://github.com/sqlfluff/sqlfluff/pull/4867)
* [@spex66](https://github.com/spex66) made their first contribution in [#4874](https://github.com/sqlfluff/sqlfluff/pull/4874)
* [@dimitris-flyr](https://github.com/dimitris-flyr) made their first contribution in [#4879](https://github.com/sqlfluff/sqlfluff/pull/4879)
* [@JasonGluck](https://github.com/JasonGluck) made their first contribution in [#4886](https://github.com/sqlfluff/sqlfluff/pull/4886)

## [2.1.0] - 2023-05-03

## Highlights

This release brings support for dbt 1.5+. Some internals of dbt mean
that SQFluff versions prior to this release may experience errors with
dbt versions post 1.5. In addition to that there are some dialect and
templating improvements bundled too:
* Support for custom Jinja filters.
* An additional configurable indent behaviour within `CASE WHEN` clauses.
* Additional support for bracket quoted literals in TSQL and RF06.
* Dialect improvements to Snowflake, Hive, Redshift, Postgres,
  Clickhouse, Oracle and SQLite

## What’s Changed

* Add support for Jinja filters [#4810](https://github.com/sqlfluff/sqlfluff/pull/4810) [@dmohns](https://github.com/dmohns)
* Postgres: Allow INSERT RETURNING [#4820](https://github.com/sqlfluff/sqlfluff/pull/4820) [@WittierDinosaur](https://github.com/WittierDinosaur)
* SQLite: Support partial index [#4833](https://github.com/sqlfluff/sqlfluff/pull/4833) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Make SQLFluff compatible with DBT 1.5 [#4828](https://github.com/sqlfluff/sqlfluff/pull/4828) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Snowflake dialect: Add support for comment clause in the create warehouse statement [#4823](https://github.com/sqlfluff/sqlfluff/pull/4823) [@moreaupascal56](https://github.com/moreaupascal56)
* fix(dialect-clickhouse): Support DROP statements [#4821](https://github.com/sqlfluff/sqlfluff/pull/4821) [@germainlefebvre4](https://github.com/germainlefebvre4)
* Hive: INSERT INTO without TABLE keyword [#4819](https://github.com/sqlfluff/sqlfluff/pull/4819) [@greg-finley](https://github.com/greg-finley)
* Fix: Small typo in error message [#4814](https://github.com/sqlfluff/sqlfluff/pull/4814) [@JavierMonton](https://github.com/JavierMonton)
* Redshift: Support with no schema binding [#4813](https://github.com/sqlfluff/sqlfluff/pull/4813) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Detect tsql square bracket quotes for RF06 #4724 [#4781](https://github.com/sqlfluff/sqlfluff/pull/4781) [@daviewales](https://github.com/daviewales)
* Apply implicit indents to `WHEN` blocks and introduce `indented_then_contents` [#4755](https://github.com/sqlfluff/sqlfluff/pull/4755) [@borchero](https://github.com/borchero)
* Oracle: Update Drop Behaviour [#4803](https://github.com/sqlfluff/sqlfluff/pull/4803) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Oracle: Update bare functions [#4804](https://github.com/sqlfluff/sqlfluff/pull/4804) [@WittierDinosaur](https://github.com/WittierDinosaur)

## New Contributors

* [@daviewales](https://github.com/daviewales) made their first contribution in [#4781](https://github.com/sqlfluff/sqlfluff/pull/4781)

## [2.0.7] - 2023-04-20

## Highlights

This is a bugfix release to resolve two regressions included in 2.0.6
related to implicit indents. This also includes a bugfix for config
file on osx, contributed by first time contributor [@jpuris](https://github.com/jpuris) 🎉.

## What’s Changed

* Fix regression in implicit indents [#4798](https://github.com/sqlfluff/sqlfluff/pull/4798) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix bug with brackets and implicit indents [#4797](https://github.com/sqlfluff/sqlfluff/pull/4797) [@alanmcruickshank](https://github.com/alanmcruickshank)
* fix: correct macos/osx config file location [#4795](https://github.com/sqlfluff/sqlfluff/pull/4795) [@jpuris](https://github.com/jpuris)

## New Contributors

* [@jpuris](https://github.com/jpuris) made their first contribution in [#4795](https://github.com/sqlfluff/sqlfluff/pull/4795)

## [2.0.6] - 2023-04-19

## Highlights

* Introduction of a `--quiet` option for the CLI for situations
  where less output is useful.
* When using the `--force` option is used for `sqlfluff fix` each
  file is fixed during the linting process rather than at the end.
* Bugfixes to comment and templated section indentation.
* Performance improvements to parsing.
* Bugfix to macros triggering LT01.
* Renaming `layout.end-of-file` to `layout.end_of_file` in line
  with other rules.
* Dialect improvements to SparkSQL, BigQuery, Hive & Snowflake.


## What’s Changed

* Snowflake: Support Temporary View [#4789](https://github.com/sqlfluff/sqlfluff/pull/4789) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Inroduce `SAFE` prefix segment [#4773](https://github.com/sqlfluff/sqlfluff/pull/4773) [@dmohns](https://github.com/dmohns)
* Fix #4660: Better handling of empty files. [#4780](https://github.com/sqlfluff/sqlfluff/pull/4780) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix #3538: (Fix files as we go) [#4777](https://github.com/sqlfluff/sqlfluff/pull/4777) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix #2855: (Tech debt: check consistency in TemplatedFile init) [#4776](https://github.com/sqlfluff/sqlfluff/pull/4776) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add a --quiet option for fix [#4764](https://github.com/sqlfluff/sqlfluff/pull/4764) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix #4603 indent after Jinja 'do' directive [#4778](https://github.com/sqlfluff/sqlfluff/pull/4778) [@fredriv](https://github.com/fredriv)
* Snowflake Execute Task with Schema [#4771](https://github.com/sqlfluff/sqlfluff/pull/4771) [@Thashin](https://github.com/Thashin)
* SQLite: Support CreateTrigger [#4767](https://github.com/sqlfluff/sqlfluff/pull/4767) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Fix #2865 (AL05 exception for Redshift Semi-structured) [#4775](https://github.com/sqlfluff/sqlfluff/pull/4775) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix #4540: Untaken indents evaluation order. [#4768](https://github.com/sqlfluff/sqlfluff/pull/4768) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Use the new CollationReferenceSegment everywhere [#4770](https://github.com/sqlfluff/sqlfluff/pull/4770) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* SQLite: Fix multiple parse issues in Expression_A_Grammar [#4769](https://github.com/sqlfluff/sqlfluff/pull/4769) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* SQLite: Remove refs to RESPECT and QUALIFY [#4765](https://github.com/sqlfluff/sqlfluff/pull/4765) [@WittierDinosaur](https://github.com/WittierDinosaur)
* SQLite: Support STRICT [#4766](https://github.com/sqlfluff/sqlfluff/pull/4766) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Support hive set syntax [#4763](https://github.com/sqlfluff/sqlfluff/pull/4763) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix #4582: Comments after end of line [#4760](https://github.com/sqlfluff/sqlfluff/pull/4760) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Allow comment match with preceding line [#4758](https://github.com/sqlfluff/sqlfluff/pull/4758) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Remove the majority of greedy matchers [#4761](https://github.com/sqlfluff/sqlfluff/pull/4761) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Fix #4745: (max() error in reindent) [#4752](https://github.com/sqlfluff/sqlfluff/pull/4752) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix issue with macros triggering LT01 [#4757](https://github.com/sqlfluff/sqlfluff/pull/4757) [@alanmcruickshank](https://github.com/alanmcruickshank)
* end-of-file > end_of_file [#4753](https://github.com/sqlfluff/sqlfluff/pull/4753) [@alanmcruickshank](https://github.com/alanmcruickshank)


## [2.0.5] - 2023-04-14

## Highlights

This is a relatively swift bugfix to refine some of the changes made to
widow function indentation in `2.0.4`. In addition there are two dialect
refinements also made since that release.

## What’s Changed

* Refactor PG segments to reuse new common segments [#4726](https://github.com/sqlfluff/sqlfluff/pull/4726) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* Recognize quoted data types [#4747](https://github.com/sqlfluff/sqlfluff/pull/4747) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)


## [2.0.4] - 2023-04-14

## Highlights

This is primarily a _bugfix_ and _dialect_ release:
* Several bugfixes related to templating and indentation, in particular some
  improvements to the indentation of aliases and window functions.
* Performance improvements to the parser.
* The `--persist-timing` option is now also available on `sqlfluff fix`.
* A refresh to getting started and rule documentation.
* Dialect improvements to PostgreSQL, Athena, SparkSQL, MySQL & Snowflake.

Thanks also to [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
and [@Thashin](https://github.com/Thashin) who made their first contributions
in this release. In particular, [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
made **twenty one** contributions in their first month! 🎉🎉🎉

## What’s Changed

* SparkSQL: Improvements to lateral view, hints, sort by [#4731](https://github.com/sqlfluff/sqlfluff/pull/4731) [@bmorck](https://github.com/bmorck)
* Add ExpressionSegment to CREATE TABLE ... DEFAULT / Fix multiple parse issues in Expression_A_Grammar [#4717](https://github.com/sqlfluff/sqlfluff/pull/4717) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* Add support for the PG VACUUM statement [#4742](https://github.com/sqlfluff/sqlfluff/pull/4742) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* Simplify and fix PG array accessor segment & support expressions [#4748](https://github.com/sqlfluff/sqlfluff/pull/4748) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* SparkSQL: Allow for any ordering of create table clauses [#4721](https://github.com/sqlfluff/sqlfluff/pull/4721) [@bmorck](https://github.com/bmorck)
* Suggested started config file [#4702](https://github.com/sqlfluff/sqlfluff/pull/4702) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Indents on window functions [#4560](https://github.com/sqlfluff/sqlfluff/pull/4560) [@alanmcruickshank](https://github.com/alanmcruickshank)
* SparkSQL: Fix Group By Clause [#4732](https://github.com/sqlfluff/sqlfluff/pull/4732) [@bmorck](https://github.com/bmorck)
* Improve support for EXCLUDE table constraints in PG [#4725](https://github.com/sqlfluff/sqlfluff/pull/4725) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* Add support for dropping multiple indexes in PG [#4737](https://github.com/sqlfluff/sqlfluff/pull/4737) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* Recognize "on" value and integers for PG SET statement [#4740](https://github.com/sqlfluff/sqlfluff/pull/4740) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* Improve interval expressions on MySQL [#4746](https://github.com/sqlfluff/sqlfluff/pull/4746) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* Keep out zero length keywords [#4723](https://github.com/sqlfluff/sqlfluff/pull/4723) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* Add PG support for CREATE SCHEMA AUTHORIZATION [#4735](https://github.com/sqlfluff/sqlfluff/pull/4735) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* Add support for dropping multiple views with PostgreSQL [#4736](https://github.com/sqlfluff/sqlfluff/pull/4736) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* Add CHAR VARYING data type for PG [#4738](https://github.com/sqlfluff/sqlfluff/pull/4738) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* fix(athena): map type matching failed, array type only contains a datatype [#4739](https://github.com/sqlfluff/sqlfluff/pull/4739) [@timcosta](https://github.com/timcosta)
* Allow DML queries to be selectable in CTEs on PG [#4741](https://github.com/sqlfluff/sqlfluff/pull/4741) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* Add the CREATE/DROP CAST statements to ANSI and PG [#4744](https://github.com/sqlfluff/sqlfluff/pull/4744) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* Add support for PG SET ROLE / RESET ROLE [#4734](https://github.com/sqlfluff/sqlfluff/pull/4734) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* Support Spark Iceberg DDL [#4690](https://github.com/sqlfluff/sqlfluff/pull/4690) [@bmorck](https://github.com/bmorck)
* Fix #4680 [#4707](https://github.com/sqlfluff/sqlfluff/pull/4707) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Indent Aliases [#4706](https://github.com/sqlfluff/sqlfluff/pull/4706) [@alanmcruickshank](https://github.com/alanmcruickshank)
* SparkSQL: Improve window frame bounds [#4722](https://github.com/sqlfluff/sqlfluff/pull/4722) [@bmorck](https://github.com/bmorck)
* Add support for PG CREATE/ALTER/DROP PUBLICATION stmts [#4716](https://github.com/sqlfluff/sqlfluff/pull/4716) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* SparkSQL: Create external table support [#4692](https://github.com/sqlfluff/sqlfluff/pull/4692) [@bmorck](https://github.com/bmorck)
* SparkSQL: Fix file literal lexing [#4718](https://github.com/sqlfluff/sqlfluff/pull/4718) [@bmorck](https://github.com/bmorck)
* Add PG DROP/REASSIGN OWNED statements [#4720](https://github.com/sqlfluff/sqlfluff/pull/4720) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* SparkSQL: Add distinct to comparison operator [#4719](https://github.com/sqlfluff/sqlfluff/pull/4719) [@bmorck](https://github.com/bmorck)
* Rethink Rule Docs [#4695](https://github.com/sqlfluff/sqlfluff/pull/4695) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Performance: Reduce calls to _prune_options [#4705](https://github.com/sqlfluff/sqlfluff/pull/4705) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake: Add ReferencedVariableNameSegment to sample function [#4712](https://github.com/sqlfluff/sqlfluff/pull/4712) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Mark AM02 as fix compatible [#4714](https://github.com/sqlfluff/sqlfluff/pull/4714) [@yoichi](https://github.com/yoichi)
* Fix LT01 spacing check in templated areas [#4698](https://github.com/sqlfluff/sqlfluff/pull/4698) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* Don't do newline conversion on write [#4703](https://github.com/sqlfluff/sqlfluff/pull/4703) [@alanmcruickshank](https://github.com/alanmcruickshank)
* MySQL: CREATE/ALTER VIEW may take UNION [#4713](https://github.com/sqlfluff/sqlfluff/pull/4713) [@yoichi](https://github.com/yoichi)
* Preserve zero-length template segments [#4708](https://github.com/sqlfluff/sqlfluff/pull/4708) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* CV06: don't flag files that don't have code [#4709](https://github.com/sqlfluff/sqlfluff/pull/4709) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* Add a no-output option [#4704](https://github.com/sqlfluff/sqlfluff/pull/4704) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Jinja templater: treat "import" and "from" as templated [#4696](https://github.com/sqlfluff/sqlfluff/pull/4696) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* Capitalization rules ignore templated code only if configured to [#4697](https://github.com/sqlfluff/sqlfluff/pull/4697) [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack)
* Update getting started docs [#4700](https://github.com/sqlfluff/sqlfluff/pull/4700) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add a default for config_keywords and remove noisy error. [#4701](https://github.com/sqlfluff/sqlfluff/pull/4701) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake Select System Functions [#4687](https://github.com/sqlfluff/sqlfluff/pull/4687) [@Thashin](https://github.com/Thashin)
* SparkSQL: Add using and options clause to create view statement [#4691](https://github.com/sqlfluff/sqlfluff/pull/4691) [@bmorck](https://github.com/bmorck)
* MySQL: Add RETURN Statement [#4693](https://github.com/sqlfluff/sqlfluff/pull/4693) [@yoichi](https://github.com/yoichi)
* Safety valve for fixes in CV03 [#4685](https://github.com/sqlfluff/sqlfluff/pull/4685) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Allow persist timing on `fix` too. [#4679](https://github.com/sqlfluff/sqlfluff/pull/4679) [@alanmcruickshank](https://github.com/alanmcruickshank)
* fix{dialect-snowflake}:Alter Table Column Set/Unset Tag [#4682](https://github.com/sqlfluff/sqlfluff/pull/4682) [@Thashin](https://github.com/Thashin)
* fix{dialect-snowflake}:Execute Task [#4683](https://github.com/sqlfluff/sqlfluff/pull/4683) [@Thashin](https://github.com/Thashin)
* Make version number an argument not an option in release script. [#4677](https://github.com/sqlfluff/sqlfluff/pull/4677) [@alanmcruickshank](https://github.com/alanmcruickshank)


## New Contributors
* [@Thashin](https://github.com/Thashin) made their first contribution in [#4683](https://github.com/sqlfluff/sqlfluff/pull/4683)
* [@james-johnston-thumbtack](https://github.com/james-johnston-thumbtack) made their first contribution in [#4697](https://github.com/sqlfluff/sqlfluff/pull/4697)

## [2.0.3] - 2023-04-05

## Highlights

This is primarily a _bugfix_ and _dialect_ release:
* Several bugfixes related to templating and indentation.
* Configurable indentation before `THEN` in `CASE` statements
  (see [#4598](https://github.com/sqlfluff/sqlfluff/pull/4598)).
* Performance improvements to `TypedParser`, `LT03` & `LT04`.
* Rule timings now appear in the `--persist-timing` option for deeper
  performance understanding.
* The introduction of a Greenplum dialect.
* Dialect improvements to TSQL, Athena, Snowflake, MySQL, SparkSQL
  BigQuery, Databricks, Clickhouse & Postgres.

We also saw a _huge number of first time contributors_ with **9** contributing
in this release 🎉🏆🎉.

## What’s Changed

* Better error message for missing keywords [#4676](https://github.com/sqlfluff/sqlfluff/pull/4676) [@tunetheweb](https://github.com/tunetheweb)
* Add performance shortcuts to LT03 & LT04 [#4672](https://github.com/sqlfluff/sqlfluff/pull/4672) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Clickhouse: Add support for [LEFT] ARRAY JOIN [#4618](https://github.com/sqlfluff/sqlfluff/pull/4618) [@simpl1g](https://github.com/simpl1g)
* Postgres - allow untyped OVERLAPS clauses [#4674](https://github.com/sqlfluff/sqlfluff/pull/4674) [@tunetheweb](https://github.com/tunetheweb)
* Mark `is_alias_required` as a private class so it doesn't appear in docs [#4673](https://github.com/sqlfluff/sqlfluff/pull/4673) [@tunetheweb](https://github.com/tunetheweb)
* Fix bug in templated with clauses LT07 [#4671](https://github.com/sqlfluff/sqlfluff/pull/4671) [@alanmcruickshank](https://github.com/alanmcruickshank)
* TSQL: `OPENJSON()` [#4652](https://github.com/sqlfluff/sqlfluff/pull/4652) [@keen85](https://github.com/keen85)
* fix(RF06/L059): allows configuring prefer_quoted_keywords to deconflict with L029 [#4396](https://github.com/sqlfluff/sqlfluff/pull/4396) [@timcosta](https://github.com/timcosta)
* TSQL: `Create External Table` [#4642](https://github.com/sqlfluff/sqlfluff/pull/4642) [@aly76](https://github.com/aly76)
* Consistent indentation in `MERGE` `INSERT` clause [#4666](https://github.com/sqlfluff/sqlfluff/pull/4666) [@dmohns](https://github.com/dmohns)
* BigQuery: Fix null assignment in options segment [#4669](https://github.com/sqlfluff/sqlfluff/pull/4669) [@greg-finley](https://github.com/greg-finley)
* BigQuery: Delete table reference [#4668](https://github.com/sqlfluff/sqlfluff/pull/4668) [@greg-finley](https://github.com/greg-finley)
* TSQL: `CREATE EXTERNAL FILE FORMAT` [#4647](https://github.com/sqlfluff/sqlfluff/pull/4647) [@keen85](https://github.com/keen85)
* Remove TIME as reserved keyword in SparkSQL [#4662](https://github.com/sqlfluff/sqlfluff/pull/4662) [@bmorck](https://github.com/bmorck)
* Start of the Greenplum dialect implementation  [#4661](https://github.com/sqlfluff/sqlfluff/pull/4661) [@JackWolverson](https://github.com/JackWolverson)
* Enable configuring whether to require indent before THEN [#4598](https://github.com/sqlfluff/sqlfluff/pull/4598) [@fredriv](https://github.com/fredriv)
* Sequence Meta Handling [#4622](https://github.com/sqlfluff/sqlfluff/pull/4622) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add support for non-quoted file paths in SparkSQL [#4650](https://github.com/sqlfluff/sqlfluff/pull/4650) [@bmorck](https://github.com/bmorck)
* Remove three RegexParsers [#4658](https://github.com/sqlfluff/sqlfluff/pull/4658) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Make parse test readout more helpful [#4657](https://github.com/sqlfluff/sqlfluff/pull/4657) [@alanmcruickshank](https://github.com/alanmcruickshank)
* TSQL: support for `sqlcmd` commands `:r` and `:setvar` [#4653](https://github.com/sqlfluff/sqlfluff/pull/4653) [@keen85](https://github.com/keen85)
* Update README with Databricks note [#4632](https://github.com/sqlfluff/sqlfluff/pull/4632) [@liamperritt](https://github.com/liamperritt)
* Athena: Fix parsing error with aliases starting with underscore [#4636](https://github.com/sqlfluff/sqlfluff/pull/4636) [@maiarareinaldo](https://github.com/maiarareinaldo)
* Snowflake: Stop ever-increasing indent in CREATE USER [#4638](https://github.com/sqlfluff/sqlfluff/pull/4638) [@roman-ef](https://github.com/roman-ef)
* TSQL: `PERIOD FOR SYSTEM_TIME` (temporal tables) [#4654](https://github.com/sqlfluff/sqlfluff/pull/4654) [@keen85](https://github.com/keen85)
* MySQL: SelectStatementSegment in CREATE/ALTER VIEW may be bracketed [#4655](https://github.com/sqlfluff/sqlfluff/pull/4655) [@yoichi](https://github.com/yoichi)
* TSQL: `CREATE EXTERNAL DATA SOURCE` [#4634](https://github.com/sqlfluff/sqlfluff/pull/4634) [@keen85](https://github.com/keen85)
* Safety valve on source fixes [#4640](https://github.com/sqlfluff/sqlfluff/pull/4640) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add SparkSQL support for LONG primitive type [#4639](https://github.com/sqlfluff/sqlfluff/pull/4639) [@bmorck](https://github.com/bmorck)
* Fix PIVOT clauses for BigQuery and SparkSQL [#4630](https://github.com/sqlfluff/sqlfluff/pull/4630) [@tunetheweb](https://github.com/tunetheweb)
* Correct BigQuery WINDOW parsing [#4629](https://github.com/sqlfluff/sqlfluff/pull/4629) [@tunetheweb](https://github.com/tunetheweb)
* Add Databricks dialect support for Unity Catalog [#4568](https://github.com/sqlfluff/sqlfluff/pull/4568) [@liamperritt](https://github.com/liamperritt)
* .simple() matching for TypedMatcher [#4612](https://github.com/sqlfluff/sqlfluff/pull/4612) [@alanmcruickshank](https://github.com/alanmcruickshank)
* --bench output with rule timings [#4601](https://github.com/sqlfluff/sqlfluff/pull/4601) [@alanmcruickshank](https://github.com/alanmcruickshank)
* MySQL: Unnamed constraints [#4616](https://github.com/sqlfluff/sqlfluff/pull/4616) [@greg-finley](https://github.com/greg-finley)
* TSQL: Create database scoped credential [#4615](https://github.com/sqlfluff/sqlfluff/pull/4615) [@greg-finley](https://github.com/greg-finley)
* fix(dialect-clickhouse): Add materialized view statement [#4605](https://github.com/sqlfluff/sqlfluff/pull/4605) [@germainlefebvre4](https://github.com/germainlefebvre4)
* Nicer formatted dbt errors [#4606](https://github.com/sqlfluff/sqlfluff/pull/4606) [@alanmcruickshank](https://github.com/alanmcruickshank)
* add parse lambda function Clickhouse [#4611](https://github.com/sqlfluff/sqlfluff/pull/4611) [@konnectr](https://github.com/konnectr)
* Support `WITH ORDINALITY` clauses in Postgres [#4599](https://github.com/sqlfluff/sqlfluff/pull/4599) [@tunetheweb](https://github.com/tunetheweb)


## New Contributors
* [@germainlefebvre4](https://github.com/germainlefebvre4) made their first contribution in [#4605](https://github.com/sqlfluff/sqlfluff/pull/4605)
* [@liamperritt](https://github.com/liamperritt) made their first contribution in [#4568](https://github.com/sqlfluff/sqlfluff/pull/4568)
* [@bmorck](https://github.com/bmorck) made their first contribution in [#4639](https://github.com/sqlfluff/sqlfluff/pull/4639)
* [@keen85](https://github.com/keen85) made their first contribution in [#4634](https://github.com/sqlfluff/sqlfluff/pull/4634)
* [@roman-ef](https://github.com/roman-ef) made their first contribution in [#4638](https://github.com/sqlfluff/sqlfluff/pull/4638)
* [@maiarareinaldo](https://github.com/maiarareinaldo) made their first contribution in [#4636](https://github.com/sqlfluff/sqlfluff/pull/4636)
* [@fredriv](https://github.com/fredriv) made their first contribution in [#4598](https://github.com/sqlfluff/sqlfluff/pull/4598)
* [@aly76](https://github.com/aly76) made their first contribution in [#4642](https://github.com/sqlfluff/sqlfluff/pull/4642)
* [@simpl1g](https://github.com/simpl1g) made their first contribution in [#4618](https://github.com/sqlfluff/sqlfluff/pull/4618)

## [2.0.2] - 2023-03-23

## Highlights

This is primarily a _bugfix_ release. Most notably this solves some of the
issues introduced in 2.0.1 around spacing within datatypes. Expressions
like `1.0::double precision` should now be spaced correctly.

Beyond that, this contains a selection of smaller bugfixes and dialect
improvements. Even for a relatively small release we saw three new
contributors (thanks [@aurany](https://github.com/aurany), [@JackWolverson](https://github.com/JackWolverson)
& [@mikaeltw](https://github.com/mikaeltw) 🎉).

The one new _feature_ (as such) is being able to now configure `LT05`
(aka `layout.long_lines`) to optionally move trailing comments _after_
the line they are found on, rather than the default behaviour of moving
them up and _before_. Users can enable this with the `trailing_comments`
configuration setting in the `indentation` section.

This release _also_ contains some performance optimisations in the parser,
especially on queries with heavily nested expressions. There will be more
to come in this space, but we hope this leads to a better experience for
many users. 🚀

## What’s Changed

* Parse Caching [#4576](https://github.com/sqlfluff/sqlfluff/pull/4576) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Data type spacing [#4592](https://github.com/sqlfluff/sqlfluff/pull/4592) [@alanmcruickshank](https://github.com/alanmcruickshank)
* MySQL: allow quoted literal in alias name [#4591](https://github.com/sqlfluff/sqlfluff/pull/4591) [@yoichi](https://github.com/yoichi)
* Make implicit indents visible in the parse tree [#4584](https://github.com/sqlfluff/sqlfluff/pull/4584) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix #4559: TSQL implicit indents on WHERE [#4583](https://github.com/sqlfluff/sqlfluff/pull/4583) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Added keywords to DB2 dialect from IBM docs [#4575](https://github.com/sqlfluff/sqlfluff/pull/4575) [@aurany](https://github.com/aurany)
* Remove matches_target_tuples (#3873) [#4561](https://github.com/sqlfluff/sqlfluff/pull/4561) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Use terminators in BaseExpression [#4577](https://github.com/sqlfluff/sqlfluff/pull/4577) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Address #1630: Optionally move comments after long line [#4558](https://github.com/sqlfluff/sqlfluff/pull/4558) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Added schema to set statement [#4580](https://github.com/sqlfluff/sqlfluff/pull/4580) [@JackWolverson](https://github.com/JackWolverson)
* Refactor lint_line_length and fix comma bug [#4564](https://github.com/sqlfluff/sqlfluff/pull/4564) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix untaken indent bug [#4562](https://github.com/sqlfluff/sqlfluff/pull/4562) [@alanmcruickshank](https://github.com/alanmcruickshank)
* SQLite: Fix SELECT LIMIT [#4566](https://github.com/sqlfluff/sqlfluff/pull/4566) [@greg-finley](https://github.com/greg-finley)
* Fix #4453: Snowflake semi-stuctured casts in CV11 [#4571](https://github.com/sqlfluff/sqlfluff/pull/4571) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Name of LT07 [#4557](https://github.com/sqlfluff/sqlfluff/pull/4557) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Patch fetch and over [#4555](https://github.com/sqlfluff/sqlfluff/pull/4555) [@mikaeltw](https://github.com/mikaeltw)

## New Contributors

* [@mikaeltw](https://github.com/mikaeltw) made their first contribution in [#4555](https://github.com/sqlfluff/sqlfluff/pull/4555)
* [@JackWolverson](https://github.com/JackWolverson) made their first contribution in [#4580](https://github.com/sqlfluff/sqlfluff/pull/4580)
* [@aurany](https://github.com/aurany) made their first contribution in [#4575](https://github.com/sqlfluff/sqlfluff/pull/4575)

## [2.0.1] - 2023-03-17

## Highlights

This is mostly a bugfix release addressing some of the issues from the recent
2.0 release. Notable fixes are:
- Spacing for (as applied by `LT01`) for datatypes, hyphenated identifiers and
  casting operators.
- Several bugs in the indentation routines (`LT02`), in particular with implicit
  indents.
- Fixing a conflict between `LT09` and `LT02`, by only limiting `LT09` to bringing
  targets onto a single line if there is only one select target **and** that it
  contains no newlines.
- Supporting arrays, and the new rules configuration more effectively in `pyproject.toml`.
- Configuring dialects on a file by file basis using inline comments now works.

This release also brings one small new feature in allowing additional flags to
be passed to SQLFluff when called as a `pre-commit` hook.

Thanks especially to [@JavierMonton](https://github.com/JavierMonton) and
[@LauraRichter](https://github.com/LauraRichter) who made their first contributions
to the project as part of this release! 🎉🏆

## What’s Changed

* Add support for arrays in TOML configuration [#4387](https://github.com/sqlfluff/sqlfluff/pull/4387) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* Rethink test segregation in CI [#4547](https://github.com/sqlfluff/sqlfluff/pull/4547) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix #4515 and add more test cases [#4525](https://github.com/sqlfluff/sqlfluff/pull/4525) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add additional flags to `sqlfluff` invocations in pre-commit hooks [#4546](https://github.com/sqlfluff/sqlfluff/pull/4546) [@borchero](https://github.com/borchero)
* Resolve #4484 (issues with indented_joins indents) [#4544](https://github.com/sqlfluff/sqlfluff/pull/4544) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Per file dialect selection fix [#4518](https://github.com/sqlfluff/sqlfluff/pull/4518) [@LauraRichter](https://github.com/LauraRichter)
* MySQL: Add CREATE INDEX [#4538](https://github.com/sqlfluff/sqlfluff/pull/4538) [@yoichi](https://github.com/yoichi)
* Resolve implicit indent issues when catching negative indents [#4543](https://github.com/sqlfluff/sqlfluff/pull/4543) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Github Action Deprecations [#4545](https://github.com/sqlfluff/sqlfluff/pull/4545) [@alanmcruickshank](https://github.com/alanmcruickshank)
* LT09 and multiline select targets [#4529](https://github.com/sqlfluff/sqlfluff/pull/4529) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Remove Codecov from CI [#4535](https://github.com/sqlfluff/sqlfluff/pull/4535) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Bigquery hyphentated identifiers [#4530](https://github.com/sqlfluff/sqlfluff/pull/4530) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Attempt in-house coverage [#4532](https://github.com/sqlfluff/sqlfluff/pull/4532) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Postgres datatype spacing issues [#4528](https://github.com/sqlfluff/sqlfluff/pull/4528) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Support new rules config in toml files. [#4526](https://github.com/sqlfluff/sqlfluff/pull/4526) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Resolve #1146 (log propagation) [#4513](https://github.com/sqlfluff/sqlfluff/pull/4513) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake: Optional quotes for `create user` statement [#4514](https://github.com/sqlfluff/sqlfluff/pull/4514) [@JavierMonton](https://github.com/JavierMonton)

## New Contributors

* [@JavierMonton](https://github.com/JavierMonton) made their first contribution in [#4514](https://github.com/sqlfluff/sqlfluff/pull/4514)
* [@LauraRichter](https://github.com/LauraRichter) made their first contribution in [#4518](https://github.com/sqlfluff/sqlfluff/pull/4518)

## [2.0.0] - 2023-03-13

## Highlights

Upgrading to 2.0 brings several important **breaking changes**:

* All bundled rules have been recoded, both from generic `L00X` formats
  into groups within similar codes (e.g. an *aliasing* group with codes
  of the format `AL0X`), but also given *names* to allow much clearer
  referencing (e.g. `aliasing.column`).
* [Configuring rules](https://docs.sqlfluff.com/en/latest/configuration.html#rule-configuration)
  now uses the rule *name* rather than the rule *code* to
  specify the section. Any unrecognised references in config files (whether
  they are references which *do* match existing rules by code or alias, or
  whether the match no rules at all) will raise warnings at runtime.
* A complete re-write of layout and whitespace handling rules (see
  [layout](https://docs.sqlfluff.com/en/latest/layout.html)), and with
  that a change in how layout is configured (see
  [configuring layout](https://docs.sqlfluff.com/en/latest/layout.html#configuring-layout))
  and the combination of some rules that were previously separate. One
  example of this is that the legacy rules `L001`, `L005`, `L006`, `L008`,
  `L023`, `L024`, `L039`, `L048` & `L071` have been combined simply into
  [LT01](https://docs.sqlfluff.com/en/latest/rules.html#sqlfluff.rules.sphinx.Rule_LT01).
* Dropping support for dbt versions before `1.1`.

To help users upgrade to 2.0, we've put together a recommended process
as part of our [release notes](https://docs.sqlfluff.com/en/latest/releasenotes.html#upgrading-from-1-x-to-2-0).

Beyond the breaking changes, this release brings *a load* of additional
changes:

* Introduces the `sqlfluff format` CLI command (a la `sqlfmt` or `black`)
  to auto-format sql files using a known set of _fairly safe_ rules.
* Databricks as a distinct new dialect (rather than as previously an alias
  for `sparksql`).
* Performance improvements in our parsing engine.
* Dialect improvements to _almost all of them_.

As a new major release, especially with significant rewrites of large
portions of the codebase, we recommend using [compatible release](https://peps.python.org/pep-0440/#compatible-release)
specifiers in your dependencies (i.e. `sqlfluff~=2.0.0`) so that you
can automatically take advantage of any bugfix releases in the coming
weeks. The alpha releases of 2.0.0 have been tested on a range of large
projects, but we know that the range of use cases _"in the wild"_ is
very diverse. If you do experience issues, please post them
[on GitHub](https://github.com/sqlfluff/sqlfluff/issues/new/choose)
in the usual manner.

Finally thanks to everyone who has worked on this release, especially
[@konnectr](https://github.com/konnectr),
[@ValentinCrr](https://github.com/ValentinCrr),
[@FabianScheidt](https://github.com/FabianScheidt),
[@dflem97](https://github.com/dflem97),
[@timcosta](https://github.com/timcosta),
[@AidanHarveyNelson](https://github.com/AidanHarveyNelson),
[@joar](https://github.com/joar),
[@jmpfar](https://github.com/jmpfar),
[@jared-rimmer](https://github.com/jared-rimmer),
[@vesatoivonen](https://github.com/vesatoivonen),
[@briankravec](https://github.com/briankravec),
[@saintamh](https://github.com/saintamh),
[@tdurieux](https://github.com/tdurieux),
[@baa-ableton](https://github.com/baa-ableton),
& [@WillAyd](https://github.com/WillAyd) who made their first contributions
during the development of 2.0.0. Thanks for your contributions, and
especially your patience in the slightly slower release of your efforts
into the wild. 🙏🎉

## What’s Changed

* Revise templating and lexing of calls. [#4506](https://github.com/sqlfluff/sqlfluff/pull/4506) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Struct Access Spacing [#4512](https://github.com/sqlfluff/sqlfluff/pull/4512) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Array and Struct Spacing [#4511](https://github.com/sqlfluff/sqlfluff/pull/4511) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add a deprecation warning for removed config option. [#4509](https://github.com/sqlfluff/sqlfluff/pull/4509) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Bigquery spacing (#4508) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix #4433 (more untaken positive indents) [#4499](https://github.com/sqlfluff/sqlfluff/pull/4499) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix parse error on double parentheses [#4504](https://github.com/sqlfluff/sqlfluff/pull/4504) [@yoichi](https://github.com/yoichi)
* 2.0.0 Migration Guide [#4498](https://github.com/sqlfluff/sqlfluff/pull/4498) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Handle missing aliases and align constraints better [#4493](https://github.com/sqlfluff/sqlfluff/pull/4493) [@alanmcruickshank](https://github.com/alanmcruickshank)
* TSQL: Add support For Clause [#4501](https://github.com/sqlfluff/sqlfluff/pull/4501) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* Allow Jinja rule to loop safely [#4495](https://github.com/sqlfluff/sqlfluff/pull/4495) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Trigger CI tests for merge groups [#4503](https://github.com/sqlfluff/sqlfluff/pull/4503) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Update Readme and Contributing [#4502](https://github.com/sqlfluff/sqlfluff/pull/4502) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Update layout docs [#4500](https://github.com/sqlfluff/sqlfluff/pull/4500) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Bug in operator precedence [#4497](https://github.com/sqlfluff/sqlfluff/pull/4497) [@alanmcruickshank](https://github.com/alanmcruickshank)
* BigQuery: correct query syntax for single column `UNPIVOT` clauses [#4494](https://github.com/sqlfluff/sqlfluff/pull/4494) [@imrehg](https://github.com/imrehg)
* Fix #4485 [#4491](https://github.com/sqlfluff/sqlfluff/pull/4491) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Update reserved keywords in Athena language [#4490](https://github.com/sqlfluff/sqlfluff/pull/4490) [@ValentinCrr](https://github.com/ValentinCrr)
* Clickhouse support all join types  [#4488](https://github.com/sqlfluff/sqlfluff/pull/4488) [@konnectr](https://github.com/konnectr)
* Snowflake semi-structured spacing [#4487](https://github.com/sqlfluff/sqlfluff/pull/4487) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Prep version 2.0.0a6 [#4476](https://github.com/sqlfluff/sqlfluff/pull/4476) [@github-actions](https://github.com/github-actions)
* Fix #4367 [#4479](https://github.com/sqlfluff/sqlfluff/pull/4479) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Teradata: Improve COLLECT STATS parsing [#4478](https://github.com/sqlfluff/sqlfluff/pull/4478) [@dflem97](https://github.com/dflem97)
* Add a sqlfluff format CLI command [#4473](https://github.com/sqlfluff/sqlfluff/pull/4473) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Recode and disable L031 -> AL07 [#4471](https://github.com/sqlfluff/sqlfluff/pull/4471) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Named Config (part 2) [#4470](https://github.com/sqlfluff/sqlfluff/pull/4470) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Rule config lookup improvements & config warnings [#4465](https://github.com/sqlfluff/sqlfluff/pull/4465) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Recode L050 [#4468](https://github.com/sqlfluff/sqlfluff/pull/4468) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Implicit indent fixes #4467 [#4469](https://github.com/sqlfluff/sqlfluff/pull/4469) [@alanmcruickshank](https://github.com/alanmcruickshank)
* ANSI: Add IfExistsGrammar to DropTrigger [#4466](https://github.com/sqlfluff/sqlfluff/pull/4466) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Rules Reorg Mopup [#4462](https://github.com/sqlfluff/sqlfluff/pull/4462) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Layout Rules Recode (part 2) [#4456](https://github.com/sqlfluff/sqlfluff/pull/4456) [@alanmcruickshank](https://github.com/alanmcruickshank)
* fix(athena): resolve errors parsing around maps, structs, and arrays [#4391](https://github.com/sqlfluff/sqlfluff/pull/4391) [@timcosta](https://github.com/timcosta)
* Layout Rules Recode (part 1) [#4432](https://github.com/sqlfluff/sqlfluff/pull/4432) [@alanmcruickshank](https://github.com/alanmcruickshank)
* TSQL: EXEC string literal [#4458](https://github.com/sqlfluff/sqlfluff/pull/4458) [@jpers36](https://github.com/jpers36)
* Teradata: Added SET QUERY_BAND statement  [#4459](https://github.com/sqlfluff/sqlfluff/pull/4459) [@dflem97](https://github.com/dflem97)
* Teradata: Added TOP select clause modifier [#4461](https://github.com/sqlfluff/sqlfluff/pull/4461) [@dflem97](https://github.com/dflem97)
* Teradata: Addition of comparison operator extensions [#4451](https://github.com/sqlfluff/sqlfluff/pull/4451) [@dflem97](https://github.com/dflem97)
* Add extensions and plugin section to the README.md [#4454](https://github.com/sqlfluff/sqlfluff/pull/4454) [@jared-rimmer](https://github.com/jared-rimmer)
* Convention rules bundle [#4448](https://github.com/sqlfluff/sqlfluff/pull/4448) [@alanmcruickshank](https://github.com/alanmcruickshank)
* References rule bundle [#4446](https://github.com/sqlfluff/sqlfluff/pull/4446) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Structure and Ambiguous rule bundles [#4444](https://github.com/sqlfluff/sqlfluff/pull/4444) [@alanmcruickshank](https://github.com/alanmcruickshank)
* TSQL: Bare functions [#4439](https://github.com/sqlfluff/sqlfluff/pull/4439) [@jpers36](https://github.com/jpers36)
* Pull dbt CI tests forward to 1.1 and 1.4 [#4442](https://github.com/sqlfluff/sqlfluff/pull/4442) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Teradata: Added "AND STATS" options when creating table [#4440](https://github.com/sqlfluff/sqlfluff/pull/4440) [@dflem97](https://github.com/dflem97)
* Add Databricks as a distinct dialect [#4438](https://github.com/sqlfluff/sqlfluff/pull/4438) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Remove importlib deprecated methods [#4437](https://github.com/sqlfluff/sqlfluff/pull/4437) [@alanmcruickshank](https://github.com/alanmcruickshank)
* SQLite: Support PRAGMA statements [#4431](https://github.com/sqlfluff/sqlfluff/pull/4431) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Proposed graceful handling of noqa by L016 (#4248) [#4424](https://github.com/sqlfluff/sqlfluff/pull/4424) [@alanmcruickshank](https://github.com/alanmcruickshank)
* DuckDb: Allow quoted literals as identifiers [#4410](https://github.com/sqlfluff/sqlfluff/pull/4410) [@WittierDinosaur](https://github.com/WittierDinosaur)
* SQLite Refactor to reduce statement and keyword scope [#4409](https://github.com/sqlfluff/sqlfluff/pull/4409) [@WittierDinosaur](https://github.com/WittierDinosaur)
* L046 and L056 recode [#4430](https://github.com/sqlfluff/sqlfluff/pull/4430) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Recode Aliasing Rules [#4427](https://github.com/sqlfluff/sqlfluff/pull/4427) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Adjust MySQL dialect to support combination of not-null, default and … [#4426](https://github.com/sqlfluff/sqlfluff/pull/4426) [@FabianScheidt](https://github.com/FabianScheidt)
* Revert some changes to tox [#4428](https://github.com/sqlfluff/sqlfluff/pull/4428) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Migrate capitalisation rules to plugin and recode [#4413](https://github.com/sqlfluff/sqlfluff/pull/4413) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Prep version 2.0.0a5 [#4419](https://github.com/sqlfluff/sqlfluff/pull/4419) [@github-actions](https://github.com/github-actions)
* Handle long lines without trailing newlines gracefully (#4386) [#4423](https://github.com/sqlfluff/sqlfluff/pull/4423) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Resolve #4184 (index error in L007) [#4422](https://github.com/sqlfluff/sqlfluff/pull/4422) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Handle untaken positive indents with taken negative pair. [#4420](https://github.com/sqlfluff/sqlfluff/pull/4420) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Postgres: AS MATERIALIZED support [#4417](https://github.com/sqlfluff/sqlfluff/pull/4417) [@saintamh](https://github.com/saintamh)
* Align warnings config with example shown [#4421](https://github.com/sqlfluff/sqlfluff/pull/4421) [@briankravec](https://github.com/briankravec)
* BigQuery: parse "AS description" part of assert expressions [#4418](https://github.com/sqlfluff/sqlfluff/pull/4418) [@yoichi](https://github.com/yoichi)
* Deprecate doc decorators (replace with metaclass) [#4415](https://github.com/sqlfluff/sqlfluff/pull/4415) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Enable noqa using aliases and groups [#4414](https://github.com/sqlfluff/sqlfluff/pull/4414) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add rule names to CLI outputs [#4400](https://github.com/sqlfluff/sqlfluff/pull/4400) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Postgres: Remove execution keyword inherited from ANSI [#4411](https://github.com/sqlfluff/sqlfluff/pull/4411) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Rule names, aliases and more complicated selection. [#4399](https://github.com/sqlfluff/sqlfluff/pull/4399) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Postgres: Support Recursive View [#4412](https://github.com/sqlfluff/sqlfluff/pull/4412) [@WittierDinosaur](https://github.com/WittierDinosaur)
* T-SQL: Implement BULK INSERT statement [#4381](https://github.com/sqlfluff/sqlfluff/pull/4381) [@borchero](https://github.com/borchero)
* L062: Add match_source (#4172) [#4335](https://github.com/sqlfluff/sqlfluff/pull/4335) [@vesatoivonen](https://github.com/vesatoivonen)
* TSQL: Add SET to ALTER TABLE [#4407](https://github.com/sqlfluff/sqlfluff/pull/4407) [@jared-rimmer](https://github.com/jared-rimmer)
* Snowflake: ALTER STORAGE INTEGRATION segment [#4406](https://github.com/sqlfluff/sqlfluff/pull/4406) [@jared-rimmer](https://github.com/jared-rimmer)
* Fix incorrect link to pre-commit docs [#4405](https://github.com/sqlfluff/sqlfluff/pull/4405) [@pdebelak](https://github.com/pdebelak)
* Add Snowflake dialect ALTER ROLE segment [#4403](https://github.com/sqlfluff/sqlfluff/pull/4403) [@jared-rimmer](https://github.com/jared-rimmer)
* Improving Postgres create index statement [#4356](https://github.com/sqlfluff/sqlfluff/pull/4356) [@jmpfar](https://github.com/jmpfar)
* Resolve #4291: Comments forcing unexpected indents. [#4384](https://github.com/sqlfluff/sqlfluff/pull/4384) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Resolve #4294: Comments affecting indentation [#4337](https://github.com/sqlfluff/sqlfluff/pull/4337) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Resolve #4292: Window function long line fixes [#4383](https://github.com/sqlfluff/sqlfluff/pull/4383) [@alanmcruickshank](https://github.com/alanmcruickshank)
* TSQL: ALTER INDEX [#4364](https://github.com/sqlfluff/sqlfluff/pull/4364) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* Added Varying Keyword to allowed data type segments [#4375](https://github.com/sqlfluff/sqlfluff/pull/4375) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* Add ruff linter [#4372](https://github.com/sqlfluff/sqlfluff/pull/4372) [@greg-finley](https://github.com/greg-finley)
* Fix postgres column constraint default syntax [#4379](https://github.com/sqlfluff/sqlfluff/pull/4379) [@pdebelak](https://github.com/pdebelak)
* Allow function names to have a leading underscore [#4377](https://github.com/sqlfluff/sqlfluff/pull/4377) [@gavin-tsang](https://github.com/gavin-tsang)
* TSQL: Merge Hints [#4354](https://github.com/sqlfluff/sqlfluff/pull/4354) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* TSQL: Temporal Table [#4358](https://github.com/sqlfluff/sqlfluff/pull/4358) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* TSQL: ALTER TABLE [#4369](https://github.com/sqlfluff/sqlfluff/pull/4369) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* Bugfix: Duckdb SELECT * [#4365](https://github.com/sqlfluff/sqlfluff/pull/4365) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: TABLESAMPLE query [#4357](https://github.com/sqlfluff/sqlfluff/pull/4357) [@greg-finley](https://github.com/greg-finley)
* reindent refactor [#4338](https://github.com/sqlfluff/sqlfluff/pull/4338) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake: INSERT INTO [#4363](https://github.com/sqlfluff/sqlfluff/pull/4363) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* Docs: correct toml syntax of pyproject.toml file config example [#4361](https://github.com/sqlfluff/sqlfluff/pull/4361) [@imrehg](https://github.com/imrehg)
* Allowed Naked Identifiers [#4359](https://github.com/sqlfluff/sqlfluff/pull/4359) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* TSQL: TABLESAMPLE [#4353](https://github.com/sqlfluff/sqlfluff/pull/4353) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* Tsql: Function Parameters [#4352](https://github.com/sqlfluff/sqlfluff/pull/4352) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* Postgres: Storage parameters [#4350](https://github.com/sqlfluff/sqlfluff/pull/4350) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* TSQL: Bare Function Set [#4351](https://github.com/sqlfluff/sqlfluff/pull/4351) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* Postgres: View options [#4340](https://github.com/sqlfluff/sqlfluff/pull/4340) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* BigQuery: SELECT DISTINCT AS STRUCT [#4341](https://github.com/sqlfluff/sqlfluff/pull/4341) [@joar](https://github.com/joar)
* Snowflake: Fix Alter Warehouse [#4344](https://github.com/sqlfluff/sqlfluff/pull/4344) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* Parser: Optimise lookahead_match [#4327](https://github.com/sqlfluff/sqlfluff/pull/4327) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Add support for dbt test macros [#4319](https://github.com/sqlfluff/sqlfluff/pull/4319) [@pdebelak](https://github.com/pdebelak)
* Bracket complex expressions before applying :: operator in Rule L067 [#4326](https://github.com/sqlfluff/sqlfluff/pull/4326) [@pdebelak](https://github.com/pdebelak)
* Prep version 2.0.0a4 [#4322](https://github.com/sqlfluff/sqlfluff/pull/4322) [@github-actions](https://github.com/github-actions)
* BigQuery: Alter table alter column [#4316](https://github.com/sqlfluff/sqlfluff/pull/4316) [@greg-finley](https://github.com/greg-finley)
* Handle renamed dbt exceptions [#4317](https://github.com/sqlfluff/sqlfluff/pull/4317) [@greg-finley](https://github.com/greg-finley)
* Parser: Fix early exit for simple matchers [#4305](https://github.com/sqlfluff/sqlfluff/pull/4305) [@WittierDinosaur](https://github.com/WittierDinosaur)
* MySQL: Add CREATE DATABASE and ALTER DATABASE [#4307](https://github.com/sqlfluff/sqlfluff/pull/4307) [@yoichi](https://github.com/yoichi)
* BigQuery: Add ALTER VIEW [#4306](https://github.com/sqlfluff/sqlfluff/pull/4306) [@yoichi](https://github.com/yoichi)
* toml: only install `toml` dependency if < Python 3.11 (otherwise use builtin `tomllib`) [#4303](https://github.com/sqlfluff/sqlfluff/pull/4303) [@kevinmarsh](https://github.com/kevinmarsh)
* Fix #4024 example plugin unit tests import [#4302](https://github.com/sqlfluff/sqlfluff/pull/4302) [@matthieucan](https://github.com/matthieucan)
* Prep version 2.0.0a3 [#4290](https://github.com/sqlfluff/sqlfluff/pull/4290) [@github-actions](https://github.com/github-actions)
* Move ISSUE from Snwoflake reserved keywords to unreserved ones [#4279](https://github.com/sqlfluff/sqlfluff/pull/4279) [@KaoutherElhamdi](https://github.com/KaoutherElhamdi)
* Due to performance and other issues, revert the osmosis implementation of the templater for now [#4273](https://github.com/sqlfluff/sqlfluff/pull/4273) [@barrywhart](https://github.com/barrywhart)
* Simplify lexing [#4289](https://github.com/sqlfluff/sqlfluff/pull/4289) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix #4255 (Fix exception on mixed indent description) [#4288](https://github.com/sqlfluff/sqlfluff/pull/4288) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix #4253 (incorrect trigger of L006 around placeholders) [#4287](https://github.com/sqlfluff/sqlfluff/pull/4287) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix #4249 (TSQL block comment indents) [#4286](https://github.com/sqlfluff/sqlfluff/pull/4286) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix #4252 (Resolve multiple sensible indents) [#4285](https://github.com/sqlfluff/sqlfluff/pull/4285) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Parser Performance: Cache segment string repr to reduce function calls [#4278](https://github.com/sqlfluff/sqlfluff/pull/4278) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Snowflake: GRANT SUPPORT CASES [#4283](https://github.com/sqlfluff/sqlfluff/pull/4283) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Dialect: duckdb [#4284](https://github.com/sqlfluff/sqlfluff/pull/4284) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Snowflake: Add variable pattern to CopyIntoTable [#4275](https://github.com/sqlfluff/sqlfluff/pull/4275) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: Non-reserved keyword bugfix [#4277](https://github.com/sqlfluff/sqlfluff/pull/4277) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Hive: Add Table constraints DISABLE VALIDATE [#4281](https://github.com/sqlfluff/sqlfluff/pull/4281) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Snowflake: Add Python and Java UDF support [#4280](https://github.com/sqlfluff/sqlfluff/pull/4280) [@WittierDinosaur](https://github.com/WittierDinosaur)
* SparkSQL: Support DIV binary operator [#4282](https://github.com/sqlfluff/sqlfluff/pull/4282) [@WittierDinosaur](https://github.com/WittierDinosaur)
* BigQuery: Add ALTER TABLE [#4272](https://github.com/sqlfluff/sqlfluff/pull/4272) [@yoichi](https://github.com/yoichi)
* Snowflake: Update bare functions [#4276](https://github.com/sqlfluff/sqlfluff/pull/4276) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Improve Dockerfile to reduce image size [#4262](https://github.com/sqlfluff/sqlfluff/pull/4262) [@tdurieux](https://github.com/tdurieux)
* Prep version 2.0.0a2 [#4247](https://github.com/sqlfluff/sqlfluff/pull/4247) [@github-actions](https://github.com/github-actions)
* Push indents to after comments [#4239](https://github.com/sqlfluff/sqlfluff/pull/4239) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Templated fix improvements and indentation [#4245](https://github.com/sqlfluff/sqlfluff/pull/4245) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix block comment indent fixes #4224 [#4240](https://github.com/sqlfluff/sqlfluff/pull/4240) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix for #4222 [#4236](https://github.com/sqlfluff/sqlfluff/pull/4236) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake: Allow multiple unpivot [#4242](https://github.com/sqlfluff/sqlfluff/pull/4242) [@greg-finley](https://github.com/greg-finley)
* postgres: add row-level locks to SELECT statements [#4209](https://github.com/sqlfluff/sqlfluff/pull/4209) [@Yiwen-Gao](https://github.com/Yiwen-Gao)
* Add more parsing logic for db2 [#4206](https://github.com/sqlfluff/sqlfluff/pull/4206) [@NelsonTorres](https://github.com/NelsonTorres)
* Include the filename in critical exceptions [#4225](https://github.com/sqlfluff/sqlfluff/pull/4225) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Update Readme Badges [#4219](https://github.com/sqlfluff/sqlfluff/pull/4219) [@alanmcruickshank](https://github.com/alanmcruickshank)
* diff-quality: Handle the case where there are no files to check [#4220](https://github.com/sqlfluff/sqlfluff/pull/4220) [@barrywhart](https://github.com/barrywhart)
* Prep version 2.0.0a1 [#4203](https://github.com/sqlfluff/sqlfluff/pull/4203) [@github-actions](https://github.com/github-actions)
* Fixed False Positive for L037 [#4198](https://github.com/sqlfluff/sqlfluff/pull/4198) [@WillAyd](https://github.com/WillAyd)
* Fix #4215 [#4217](https://github.com/sqlfluff/sqlfluff/pull/4217) [@alanmcruickshank](https://github.com/alanmcruickshank)
* don't consider templated whitespace [#4213](https://github.com/sqlfluff/sqlfluff/pull/4213) [@alanmcruickshank](https://github.com/alanmcruickshank)
* show fatal errors regardless [#4214](https://github.com/sqlfluff/sqlfluff/pull/4214) [@alanmcruickshank](https://github.com/alanmcruickshank)
* don't pickle the templater [#4208](https://github.com/sqlfluff/sqlfluff/pull/4208) [@alanmcruickshank](https://github.com/alanmcruickshank)
* MySQL: Support column character set and collation [#4204](https://github.com/sqlfluff/sqlfluff/pull/4204) [@yoichi](https://github.com/yoichi)
* Fix some issues with Docker Compose environment [#4201](https://github.com/sqlfluff/sqlfluff/pull/4201) [@barrywhart](https://github.com/barrywhart)
* Implicit Indents [#4054](https://github.com/sqlfluff/sqlfluff/pull/4054) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Tweak Coveralls settings [#4199](https://github.com/sqlfluff/sqlfluff/pull/4199) [@barrywhart](https://github.com/barrywhart)
* In addition to Codecov, also upload to Coveralls [#4197](https://github.com/sqlfluff/sqlfluff/pull/4197) [@barrywhart](https://github.com/barrywhart)
* Fix: create table default cast returns unparsable section [#4192](https://github.com/sqlfluff/sqlfluff/pull/4192) [@NelsonTorres](https://github.com/NelsonTorres)
* Fix JSON parsing issue with diff-quality plugin [#4190](https://github.com/sqlfluff/sqlfluff/pull/4190) [@barrywhart](https://github.com/barrywhart)
* Codecov migration [#4195](https://github.com/sqlfluff/sqlfluff/pull/4195) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Stop adding trailing os.sep if ignore file is on the root of the file… [#4182](https://github.com/sqlfluff/sqlfluff/pull/4182) [@baa-ableton](https://github.com/baa-ableton)
* Port dbt-osmosis templater changes to SQLFluff [#3976](https://github.com/sqlfluff/sqlfluff/pull/3976) [@barrywhart](https://github.com/barrywhart)
* Reflow 4: Long Lines [#4067](https://github.com/sqlfluff/sqlfluff/pull/4067) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix comment bug on reindent [#4179](https://github.com/sqlfluff/sqlfluff/pull/4179) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Reflow 3: Reindent [#3942](https://github.com/sqlfluff/sqlfluff/pull/3942) [@alanmcruickshank](https://github.com/alanmcruickshank)

## New Contributors

* [@konnectr](https://github.com/konnectr) made their first contribution in [#4488](https://github.com/sqlfluff/sqlfluff/pull/4488)
* [@ValentinCrr](https://github.com/ValentinCrr) made their first contribution in [#4490](https://github.com/sqlfluff/sqlfluff/pull/4490)
* [@FabianScheidt](https://github.com/FabianScheidt) made their first contribution in [#4426](https://github.com/sqlfluff/sqlfluff/pull/4426)
* [@dflem97](https://github.com/dflem97) made their first contribution in [#4440](https://github.com/sqlfluff/sqlfluff/pull/4440)
* [@timcosta](https://github.com/timcosta) made their first contribution in [#4391](https://github.com/sqlfluff/sqlfluff/pull/4391)
* [@AidanHarveyNelson](https://github.com/AidanHarveyNelson) made their first contribution in [#4344](https://github.com/sqlfluff/sqlfluff/pull/4344)
* [@joar](https://github.com/joar) made their first contribution in [#4341](https://github.com/sqlfluff/sqlfluff/pull/4341)
* [@jmpfar](https://github.com/jmpfar) made their first contribution in [#4356](https://github.com/sqlfluff/sqlfluff/pull/4356)
* [@jared-rimmer](https://github.com/jared-rimmer) made their first contribution in [#4403](https://github.com/sqlfluff/sqlfluff/pull/4403)
* [@vesatoivonen](https://github.com/vesatoivonen) made their first contribution in [#4335](https://github.com/sqlfluff/sqlfluff/pull/4335)
* [@briankravec](https://github.com/briankravec) made their first contribution in [#4421](https://github.com/sqlfluff/sqlfluff/pull/4421)
* [@saintamh](https://github.com/saintamh) made their first contribution in [#4417](https://github.com/sqlfluff/sqlfluff/pull/4417)
* [@tdurieux](https://github.com/tdurieux) made their first contribution in [#4262](https://github.com/sqlfluff/sqlfluff/pull/4262)
* [@baa-ableton](https://github.com/baa-ableton) made their first contribution in [#4182](https://github.com/sqlfluff/sqlfluff/pull/4182)
* [@WillAyd](https://github.com/WillAyd) made their first contribution in [#4198](https://github.com/sqlfluff/sqlfluff/pull/4198)

## [2.0.0a6] - 2023-03-06

> NOTE: This is effectively a release candidate for testing purposes.
> There are several new features here, and breaking changes to
> configuration. We welcome testing feedback from the community, and
> the intent is that following this release there will be no more
> major breaking changes in the before the 2.0.0 release.

## Highlights

This is the sixth alpha release for 2.0.0, and effectively the first release
candidate for 2.0.0. All the intended breaking changes for the upcoming
release have now been made and only bugfixes and non breaking feature
changes should happen between this release and the full release.

It contains:
* A reorganisation of rules. All rules have been recoded, and can now be
  referred to by their name, code, alias or group. The legacy code for the
  rule is included as an alias for each rule to support some backward
  compatibility.
* Configuration files (and inline configuration flags), should now use the
  **name** of the rule rather than the **code**. Any configuration files
  which reference using legacy rules (or reference unknown rules) should
  now display warnings.
* Introduces the `sqlfluff format` CLI command (a la `sqlfmt` or `black`)
  to auto-format sql files using a known set of _fairly safe_ rules.
* Databricks as a distinct new dialect (rather than as previously an alias
  for `sparksql`).

There are also numerous dialect improvements to ANSI, Athena, TSQL, Teradata,
SQLite & MySQL.

## What’s Changed

* Fix #4367 [#4479](https://github.com/sqlfluff/sqlfluff/pull/4479) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Teradata: Improve COLLECT STATS parsing [#4478](https://github.com/sqlfluff/sqlfluff/pull/4478) [@dflem97](https://github.com/dflem97)
* Add a sqlfluff format CLI command [#4473](https://github.com/sqlfluff/sqlfluff/pull/4473) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Recode and disable L031 -> AL07 [#4471](https://github.com/sqlfluff/sqlfluff/pull/4471) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Named Config (part 2) [#4470](https://github.com/sqlfluff/sqlfluff/pull/4470) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Rule config lookup improvements & config warnings [#4465](https://github.com/sqlfluff/sqlfluff/pull/4465) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Recode L050 [#4468](https://github.com/sqlfluff/sqlfluff/pull/4468) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Implicit indent fixes #4467 [#4469](https://github.com/sqlfluff/sqlfluff/pull/4469) [@alanmcruickshank](https://github.com/alanmcruickshank)
* ANSI: Add IfExistsGrammar to DropTrigger [#4466](https://github.com/sqlfluff/sqlfluff/pull/4466) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Rules Reorg Mopup [#4462](https://github.com/sqlfluff/sqlfluff/pull/4462) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Layout Rules Recode (part 2) [#4456](https://github.com/sqlfluff/sqlfluff/pull/4456) [@alanmcruickshank](https://github.com/alanmcruickshank)
* fix(athena): resolve errors parsing around maps, structs, and arrays [#4391](https://github.com/sqlfluff/sqlfluff/pull/4391) [@timcosta](https://github.com/timcosta)
* Layout Rules Recode (part 1) [#4432](https://github.com/sqlfluff/sqlfluff/pull/4432) [@alanmcruickshank](https://github.com/alanmcruickshank)
* TSQL: EXEC string literal [#4458](https://github.com/sqlfluff/sqlfluff/pull/4458) [@jpers36](https://github.com/jpers36)
* Teradata: Added SET QUERY_BAND statement  [#4459](https://github.com/sqlfluff/sqlfluff/pull/4459) [@dflem97](https://github.com/dflem97)
* Teradata: Added TOP select clause modifier [#4461](https://github.com/sqlfluff/sqlfluff/pull/4461) [@dflem97](https://github.com/dflem97)
* Teradata: Addition of comparison operator extensions [#4451](https://github.com/sqlfluff/sqlfluff/pull/4451) [@dflem97](https://github.com/dflem97)
* Add extensions and plugin section to the README.md [#4454](https://github.com/sqlfluff/sqlfluff/pull/4454) [@jared-rimmer](https://github.com/jared-rimmer)
* Convention rules bundle [#4448](https://github.com/sqlfluff/sqlfluff/pull/4448) [@alanmcruickshank](https://github.com/alanmcruickshank)
* References rule bundle [#4446](https://github.com/sqlfluff/sqlfluff/pull/4446) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Structure and Ambiguous rule bundles [#4444](https://github.com/sqlfluff/sqlfluff/pull/4444) [@alanmcruickshank](https://github.com/alanmcruickshank)
* TSQL: Bare functions [#4439](https://github.com/sqlfluff/sqlfluff/pull/4439) [@jpers36](https://github.com/jpers36)
* Pull dbt CI tests forward to 1.1 and 1.4 [#4442](https://github.com/sqlfluff/sqlfluff/pull/4442) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Teradata: Added "AND STATS" options when creating table [#4440](https://github.com/sqlfluff/sqlfluff/pull/4440) [@dflem97](https://github.com/dflem97)
* Add Databricks as a distinct dialect [#4438](https://github.com/sqlfluff/sqlfluff/pull/4438) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Remove importlib deprecated methods [#4437](https://github.com/sqlfluff/sqlfluff/pull/4437) [@alanmcruickshank](https://github.com/alanmcruickshank)
* SQLite: Support PRAGMA statements [#4431](https://github.com/sqlfluff/sqlfluff/pull/4431) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Proposed graceful handling of noqa by L016 (#4248) [#4424](https://github.com/sqlfluff/sqlfluff/pull/4424) [@alanmcruickshank](https://github.com/alanmcruickshank)
* DuckDb: Allow quoted literals as identifiers [#4410](https://github.com/sqlfluff/sqlfluff/pull/4410) [@WittierDinosaur](https://github.com/WittierDinosaur)
* SQLite Refactor to reduce statement and keyword scope [#4409](https://github.com/sqlfluff/sqlfluff/pull/4409) [@WittierDinosaur](https://github.com/WittierDinosaur)
* L046 and L056 recode [#4430](https://github.com/sqlfluff/sqlfluff/pull/4430) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Recode Aliasing Rules [#4427](https://github.com/sqlfluff/sqlfluff/pull/4427) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Adjust MySQL dialect to support combination of not-null, default and … [#4426](https://github.com/sqlfluff/sqlfluff/pull/4426) [@FabianScheidt](https://github.com/FabianScheidt)
* Revert some changes to tox [#4428](https://github.com/sqlfluff/sqlfluff/pull/4428) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Migrate capitalisation rules to plugin and recode [#4413](https://github.com/sqlfluff/sqlfluff/pull/4413) [@alanmcruickshank](https://github.com/alanmcruickshank)

## New Contributors

* [@FabianScheidt](https://github.com/FabianScheidt) made their first contribution in [#4426](https://github.com/sqlfluff/sqlfluff/pull/4426)
* [@dflem97](https://github.com/dflem97) made their first contribution in [#4440](https://github.com/sqlfluff/sqlfluff/pull/4440)
* [@timcosta](https://github.com/timcosta) made their first contribution in [#4391](https://github.com/sqlfluff/sqlfluff/pull/4391)

## [2.0.0a5] - 2023-02-24

> NOTE: This is an alpha release for testing purposes. There are several new features
> here, and breaking changes to configuration. We welcome testing feedback from the
> community, but know that this release may feel less polished than usual.

## Highlights

This is the fifth alpha release for 2.0.0. It contains:
* Significant rework to rule naming and categorisation.
* Several performance improvements.
* Many dialect improvements to several dialects.
* Bugfixes to many of the issues raised in 2.0.0a4.

There will likely be more changes to rule classification before a full release of 2.0.0,
so anticipate that configuration files may change slightly again in future alpha releases.

## What’s Changed

* Handle long lines without trailing newlines gracefully (#4386) [#4423](https://github.com/sqlfluff/sqlfluff/pull/4423) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Resolve #4184 (index error in L007) [#4422](https://github.com/sqlfluff/sqlfluff/pull/4422) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Handle untaken positive indents with taken negative pair. [#4420](https://github.com/sqlfluff/sqlfluff/pull/4420) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Postgres: AS MATERIALIZED support [#4417](https://github.com/sqlfluff/sqlfluff/pull/4417) [@saintamh](https://github.com/saintamh)
* Align warnings config with example shown [#4421](https://github.com/sqlfluff/sqlfluff/pull/4421) [@briankravec](https://github.com/briankravec)
* BigQuery: parse "AS description" part of assert expressions [#4418](https://github.com/sqlfluff/sqlfluff/pull/4418) [@yoichi](https://github.com/yoichi)
* Deprecate doc decorators (replace with metaclass) [#4415](https://github.com/sqlfluff/sqlfluff/pull/4415) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Enable noqa using aliases and groups [#4414](https://github.com/sqlfluff/sqlfluff/pull/4414) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add rule names to CLI outputs [#4400](https://github.com/sqlfluff/sqlfluff/pull/4400) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Postgres: Remove execution keyword inherited from ANSI [#4411](https://github.com/sqlfluff/sqlfluff/pull/4411) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Rule names, aliases and more complicated selection. [#4399](https://github.com/sqlfluff/sqlfluff/pull/4399) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Postgres: Support Recursive View [#4412](https://github.com/sqlfluff/sqlfluff/pull/4412) [@WittierDinosaur](https://github.com/WittierDinosaur)
* T-SQL: Implement BULK INSERT statement [#4381](https://github.com/sqlfluff/sqlfluff/pull/4381) [@borchero](https://github.com/borchero)
* L062: Add match_source (#4172) [#4335](https://github.com/sqlfluff/sqlfluff/pull/4335) [@vesatoivonen](https://github.com/vesatoivonen)
* TSQL: Add SET to ALTER TABLE [#4407](https://github.com/sqlfluff/sqlfluff/pull/4407) [@jared-rimmer](https://github.com/jared-rimmer)
* Snowflake: ALTER STORAGE INTEGRATION segment [#4406](https://github.com/sqlfluff/sqlfluff/pull/4406) [@jared-rimmer](https://github.com/jared-rimmer)
* Fix incorrect link to pre-commit docs [#4405](https://github.com/sqlfluff/sqlfluff/pull/4405) [@pdebelak](https://github.com/pdebelak)
* Add Snowflake dialect ALTER ROLE segment [#4403](https://github.com/sqlfluff/sqlfluff/pull/4403) [@jared-rimmer](https://github.com/jared-rimmer)
* Improving Postgres create index statement [#4356](https://github.com/sqlfluff/sqlfluff/pull/4356) [@jmpfar](https://github.com/jmpfar)
* Resolve #4291: Comments forcing unexpected indents. [#4384](https://github.com/sqlfluff/sqlfluff/pull/4384) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Resolve #4294: Comments affecting indentation [#4337](https://github.com/sqlfluff/sqlfluff/pull/4337) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Resolve #4292: Window function long line fixes [#4383](https://github.com/sqlfluff/sqlfluff/pull/4383) [@alanmcruickshank](https://github.com/alanmcruickshank)
* TSQL: ALTER INDEX [#4364](https://github.com/sqlfluff/sqlfluff/pull/4364) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* Added Varying Keyword to allowed data type segments [#4375](https://github.com/sqlfluff/sqlfluff/pull/4375) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* Add ruff linter [#4372](https://github.com/sqlfluff/sqlfluff/pull/4372) [@greg-finley](https://github.com/greg-finley)
* Fix postgres column constraint default syntax [#4379](https://github.com/sqlfluff/sqlfluff/pull/4379) [@pdebelak](https://github.com/pdebelak)
* Allow function names to have a leading underscore [#4377](https://github.com/sqlfluff/sqlfluff/pull/4377) [@gavin-tsang](https://github.com/gavin-tsang)
* TSQL: Merge Hints [#4354](https://github.com/sqlfluff/sqlfluff/pull/4354) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* TSQL: Temporal Table [#4358](https://github.com/sqlfluff/sqlfluff/pull/4358) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* TSQL: ALTER TABLE [#4369](https://github.com/sqlfluff/sqlfluff/pull/4369) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* Bugfix: Duckdb SELECT * [#4365](https://github.com/sqlfluff/sqlfluff/pull/4365) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: TABLESAMPLE query [#4357](https://github.com/sqlfluff/sqlfluff/pull/4357) [@greg-finley](https://github.com/greg-finley)
* reindent refactor [#4338](https://github.com/sqlfluff/sqlfluff/pull/4338) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake: INSERT INTO [#4363](https://github.com/sqlfluff/sqlfluff/pull/4363) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* Docs: correct toml syntax of pyproject.toml file config example [#4361](https://github.com/sqlfluff/sqlfluff/pull/4361) [@imrehg](https://github.com/imrehg)
* Allowed Naked Identifiers [#4359](https://github.com/sqlfluff/sqlfluff/pull/4359) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* TSQL: TABLESAMPLE [#4353](https://github.com/sqlfluff/sqlfluff/pull/4353) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* Tsql: Function Parameters [#4352](https://github.com/sqlfluff/sqlfluff/pull/4352) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* Postgres: Storage parameters [#4350](https://github.com/sqlfluff/sqlfluff/pull/4350) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* TSQL: Bare Function Set [#4351](https://github.com/sqlfluff/sqlfluff/pull/4351) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* Postgres: View options [#4340](https://github.com/sqlfluff/sqlfluff/pull/4340) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* BigQuery: SELECT DISTINCT AS STRUCT [#4341](https://github.com/sqlfluff/sqlfluff/pull/4341) [@joar](https://github.com/joar)
* Snowflake: Fix Alter Warehouse [#4344](https://github.com/sqlfluff/sqlfluff/pull/4344) [@AidanHarveyNelson](https://github.com/AidanHarveyNelson)
* Parser: Optimise lookahead_match [#4327](https://github.com/sqlfluff/sqlfluff/pull/4327) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Add support for dbt test macros [#4319](https://github.com/sqlfluff/sqlfluff/pull/4319) [@pdebelak](https://github.com/pdebelak)
* Bracket complex expressions before applying :: operator in Rule L067 [#4326](https://github.com/sqlfluff/sqlfluff/pull/4326) [@pdebelak](https://github.com/pdebelak)

## New Contributors
* [@AidanHarveyNelson](https://github.com/AidanHarveyNelson) made their first contribution in [#4344](https://github.com/sqlfluff/sqlfluff/pull/4344)
* [@joar](https://github.com/joar) made their first contribution in [#4341](https://github.com/sqlfluff/sqlfluff/pull/4341)
* [@jmpfar](https://github.com/jmpfar) made their first contribution in [#4356](https://github.com/sqlfluff/sqlfluff/pull/4356)
* [@jared-rimmer](https://github.com/jared-rimmer) made their first contribution in [#4403](https://github.com/sqlfluff/sqlfluff/pull/4403)
* [@vesatoivonen](https://github.com/vesatoivonen) made their first contribution in [#4335](https://github.com/sqlfluff/sqlfluff/pull/4335)
* [@briankravec](https://github.com/briankravec) made their first contribution in [#4421](https://github.com/sqlfluff/sqlfluff/pull/4421)
* [@saintamh](https://github.com/saintamh) made their first contribution in [#4417](https://github.com/sqlfluff/sqlfluff/pull/4417)

## [2.0.0a4] - 2023-01-26

## Highlights

This is the fourth alpha release for 2.0.0. It contains a fix for the renamed dbt exceptions in dbt version 1.4.0, a fix for a major performance issue with the 2.0 dbt templater, and improvements to parse performance of large SQL files.

## What’s Changed

* BigQuery: Alter table alter column [#4316](https://github.com/sqlfluff/sqlfluff/pull/4316) [@greg-finley](https://github.com/greg-finley)
* Handle renamed dbt exceptions [#4317](https://github.com/sqlfluff/sqlfluff/pull/4317) [@greg-finley](https://github.com/greg-finley)
* Parser: Fix early exit for simple matchers [#4305](https://github.com/sqlfluff/sqlfluff/pull/4305) [@WittierDinosaur](https://github.com/WittierDinosaur)
* MySQL: Add CREATE DATABASE and ALTER DATABASE [#4307](https://github.com/sqlfluff/sqlfluff/pull/4307) [@yoichi](https://github.com/yoichi)
* BigQuery: Add ALTER VIEW [#4306](https://github.com/sqlfluff/sqlfluff/pull/4306) [@yoichi](https://github.com/yoichi)
* toml: only install `toml` dependency if < Python 3.11 (otherwise use builtin `tomllib`) [#4303](https://github.com/sqlfluff/sqlfluff/pull/4303) [@kevinmarsh](https://github.com/kevinmarsh)
* Fix #4024 example plugin unit tests import [#4302](https://github.com/sqlfluff/sqlfluff/pull/4302) [@matthieucan](https://github.com/matthieucan)

## [2.0.0a3] - 2023-01-16

> NOTE: This is an alpha release for testing purposes. There are several new features
> here, and breaking changes to configuration. We welcome testing feedback from the
> community, but know that this release may feel less polished than usual.

## Highlights

This is the third alpha release for 2.0.0. It contains primarily bugfixes from 2.0.0a2
to allow continued testing. In particular, some of the recent 2.0.0-related changes to the
dbt templater have been reverted, primarily due to performance and other issues. If
those issues can be resolved, the changes will be re-introduced. The long-term goal of
this work is to ease maintenance of the templater by separating dbt integration concerns
from SQLFluff concerns.

There will likely be more changes to rule classification before a full release of 2.0.0,
so anticipate that configuration files may change slightly again in future alpha releases.

## What’s Changed

* Move ISSUE from Snowflake reserved keywords to unreserved ones [#4279](https://github.com/sqlfluff/sqlfluff/pull/4279) [@KaoutherElhamdi](https://github.com/KaoutherElhamdi)
* Due to performance and other issues, revert the osmosis implementation of the templater for now [#4273](https://github.com/sqlfluff/sqlfluff/pull/4273) [@barrywhart](https://github.com/barrywhart)
* Simplify lexing [#4289](https://github.com/sqlfluff/sqlfluff/pull/4289) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix #4255 (Fix exception on mixed indent description) [#4288](https://github.com/sqlfluff/sqlfluff/pull/4288) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix #4253 (incorrect trigger of L006 around placeholders) [#4287](https://github.com/sqlfluff/sqlfluff/pull/4287) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix #4249 (TSQL block comment indents) [#4286](https://github.com/sqlfluff/sqlfluff/pull/4286) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix #4252 (Resolve multiple sensible indents) [#4285](https://github.com/sqlfluff/sqlfluff/pull/4285) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Parser Performance: Cache segment string repr to reduce function calls [#4278](https://github.com/sqlfluff/sqlfluff/pull/4278) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Snowflake: GRANT SUPPORT CASES [#4283](https://github.com/sqlfluff/sqlfluff/pull/4283) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Dialect: duckdb [#4284](https://github.com/sqlfluff/sqlfluff/pull/4284) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Snowflake: Add variable pattern to CopyIntoTable [#4275](https://github.com/sqlfluff/sqlfluff/pull/4275) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: Non-reserved keyword bugfix [#4277](https://github.com/sqlfluff/sqlfluff/pull/4277) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Hive: Add Table constraints DISABLE VALIDATE [#4281](https://github.com/sqlfluff/sqlfluff/pull/4281) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Snowflake: Add Python and Java UDF support [#4280](https://github.com/sqlfluff/sqlfluff/pull/4280) [@WittierDinosaur](https://github.com/WittierDinosaur)
* SparkSQL: Support DIV binary operator [#4282](https://github.com/sqlfluff/sqlfluff/pull/4282) [@WittierDinosaur](https://github.com/WittierDinosaur)
* BigQuery: Add ALTER TABLE [#4272](https://github.com/sqlfluff/sqlfluff/pull/4272) [@yoichi](https://github.com/yoichi)
* Snowflake: Update bare functions [#4276](https://github.com/sqlfluff/sqlfluff/pull/4276) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Improve Dockerfile to reduce image size [#4262](https://github.com/sqlfluff/sqlfluff/pull/4262) [@tdurieux](https://github.com/tdurieux)

## New Contributors

* [@tdurieux](https://github.com/tdurieux) made their first contribution in [#4262](https://github.com/sqlfluff/sqlfluff/pull/4262)

## [2.0.0a2] - 2023-01-07

## Highlights

This is the second alpha release for 2.0.0. It contains primarily bugfixes from 2.0.0a1
to allow continued testing along with dialect improvements for Snowflake, Postgres and DB2.

## What’s Changed

* Push indents to after comments [#4239](https://github.com/sqlfluff/sqlfluff/pull/4239) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Templated fix improvements and indentation [#4245](https://github.com/sqlfluff/sqlfluff/pull/4245) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix block comment indent fixes #4224 [#4240](https://github.com/sqlfluff/sqlfluff/pull/4240) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix for #4222 [#4236](https://github.com/sqlfluff/sqlfluff/pull/4236) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake: Allow multiple unpivot [#4242](https://github.com/sqlfluff/sqlfluff/pull/4242) [@greg-finley](https://github.com/greg-finley)
* postgres: add row-level locks to SELECT statements [#4209](https://github.com/sqlfluff/sqlfluff/pull/4209) [@Yiwen-Gao](https://github.com/Yiwen-Gao)
* Add more parsing logic for db2 [#4206](https://github.com/sqlfluff/sqlfluff/pull/4206) [@NelsonTorres](https://github.com/NelsonTorres)
* Include the filename in critical exceptions [#4225](https://github.com/sqlfluff/sqlfluff/pull/4225) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Update Readme Badges [#4219](https://github.com/sqlfluff/sqlfluff/pull/4219) [@alanmcruickshank](https://github.com/alanmcruickshank)
* diff-quality: Handle the case where there are no files to check [#4220](https://github.com/sqlfluff/sqlfluff/pull/4220) [@barrywhart](https://github.com/barrywhart)

## [2.0.0a1] - 2022-12-28

## Highlights

This is the first alpha version for 2.0.0. It brings all of the changes to whitespace
handing, including a total rewrite of indentation and long line logic (L003 & L016).
That brings several breaking changes to the configuration of layout, see the
[layout docs](https://docs.sqlfluff.com/en/stable/layout.html) for more details and
familiarise yourself with the new
[default configuration](https://docs.sqlfluff.com/en/stable/configuration.html#default-configuration).

In addition, for the dbt templater, this introduces a large re-write of the codebase,
dropping support for dbt versions before 1.0.0. This leverages functionality from
[dbt-osmosis](https://github.com/z3z1ma/dbt-osmosis) to reduce the amount of
functionality supported directly by SQLFluff, and performance during testing of the new
version has been reported as significantly faster.

## What’s Changed

* Fixed False Positive for L037 [#4198](https://github.com/sqlfluff/sqlfluff/pull/4198) [@WillAyd](https://github.com/WillAyd)
* Indentation bug [#4217](https://github.com/sqlfluff/sqlfluff/pull/4217) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Show fatal errors regardless [#4214](https://github.com/sqlfluff/sqlfluff/pull/4214) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Don't consider templated whitespace [#4213](https://github.com/sqlfluff/sqlfluff/pull/4213) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Don't pickle the templater [#4208](https://github.com/sqlfluff/sqlfluff/pull/4208) [@alanmcruickshank](https://github.com/alanmcruickshank)
* MySQL: Support column character set and collation [#4204](https://github.com/sqlfluff/sqlfluff/pull/4204) [@yoichi](https://github.com/yoichi)
* Fix some issues with Docker Compose environment [#4201](https://github.com/sqlfluff/sqlfluff/pull/4201) [@barrywhart](https://github.com/barrywhart)
* Implicit Indents [#4054](https://github.com/sqlfluff/sqlfluff/pull/4054) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Tweak Coveralls settings [#4199](https://github.com/sqlfluff/sqlfluff/pull/4199) [@barrywhart](https://github.com/barrywhart)
* In addition to Codecov, also upload to Coveralls [#4197](https://github.com/sqlfluff/sqlfluff/pull/4197) [@barrywhart](https://github.com/barrywhart)
* Fix: create table default cast returns unparsable section [#4192](https://github.com/sqlfluff/sqlfluff/pull/4192) [@NelsonTorres](https://github.com/NelsonTorres)
* Fix JSON parsing issue with diff-quality plugin [#4190](https://github.com/sqlfluff/sqlfluff/pull/4190) [@barrywhart](https://github.com/barrywhart)
* Codecov migration [#4195](https://github.com/sqlfluff/sqlfluff/pull/4195) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Stop adding trailing os.sep if ignore file is on the root of the file… [#4182](https://github.com/sqlfluff/sqlfluff/pull/4182) [@baa-ableton](https://github.com/baa-ableton)
* Port dbt-osmosis templater changes to SQLFluff [#3976](https://github.com/sqlfluff/sqlfluff/pull/3976) [@barrywhart](https://github.com/barrywhart)
* Reflow 4: Long Lines [#4067](https://github.com/sqlfluff/sqlfluff/pull/4067) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix comment bug on reindent [#4179](https://github.com/sqlfluff/sqlfluff/pull/4179) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Reflow 3: Reindent [#3942](https://github.com/sqlfluff/sqlfluff/pull/3942) [@alanmcruickshank](https://github.com/alanmcruickshank)

## New Contributors

* [@baa-ableton](https://github.com/baa-ableton) made their first contribution in [#4182](https://github.com/sqlfluff/sqlfluff/pull/4182)
* [@WillAyd](https://github.com/WillAyd) made their first contribution in [#4198](https://github.com/sqlfluff/sqlfluff/pull/4198)

## [1.4.5] - 2022-12-18

## Highlights

This is a bugfix release, primarily for diff-quality. In addition, a new rules for spacing
around parenthesis is also included.

This is also the final 1.x.x release. Following releases will be a series of alpha releases
for 2.x.x. If you affected by any outstanding bugs or regressions from this release, consider
either rolling _backward_ to a previous release without those issues, or failing _forward_
to on an alpha release for 2.x.x (or a full release if that's out). Note that 2.x.x will bring
a selection of breaking changes to config file structure, rule categorisation and dbt support.

## What’s Changed

* Add rule for space around parenthesis [#4131](https://github.com/sqlfluff/sqlfluff/pull/4131) [@NelsonTorres](https://github.com/NelsonTorres)
* diff-quality plugin: Print invalid JSON on parse failure [#4176](https://github.com/sqlfluff/sqlfluff/pull/4176) [@barrywhart](https://github.com/barrywhart)
* Ensure diff-quality runs the correct SQLFluff [#4175](https://github.com/sqlfluff/sqlfluff/pull/4175) [@barrywhart](https://github.com/barrywhart)

## New Contributors

* [@NelsonTorres](https://github.com/NelsonTorres) made their first contribution in [#4131](https://github.com/sqlfluff/sqlfluff/pull/4131)

## [1.4.4] - 2022-12-14

## Highlights

Bug fix for 1.4.3 which was incorrectly flagging L006 for concat operators (`||`) and other two-symbol binary operators.

## What’s Changed

* Recognise || as an operator to avoid rule L006 flagging it [#4168](https://github.com/sqlfluff/sqlfluff/pull/4168) [@tunetheweb](https://github.com/tunetheweb)
* :bug: Check verbosity level of pytest run before running certain tests [#4167](https://github.com/sqlfluff/sqlfluff/pull/4167) [@pwildenhain](https://github.com/pwildenhain)
* [snowflake] Add support for snowflake select * exclude/replace syntax [#4160](https://github.com/sqlfluff/sqlfluff/pull/4160) [@moreaupascal56](https://github.com/moreaupascal56)


## [1.4.3] - 2022-12-13

## Highlights

* Rewrote `diff-quality` plugin to run SQLFluff as a subprocess. More reliable, easier to switch between `diff-quality` and running `sqlfluff lint` directly.
* New rule L067 enforces consistent syntax for type casts.
* New rule L068 enforces a consistent number of columns in set queries (e.g. UNION).
* Initial support for Materialize dialect.

## What's Changed
* Add flyway variables support via placeholder templater [#4026](https://github.com/sqlfluff/sqlfluff/pull/4026) [@srjonemed](https://github.com/srjonemed)
* Fix Spark comparison parsing [#4066](https://github.com/sqlfluff/sqlfluff/pull/4066) [@ms32035](https://github.com/ms32035)
* Add errors and fails to pytest summary [#4076](https://github.com/sqlfluff/sqlfluff/pull/4076) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Storage reference segment [#4057](https://github.com/sqlfluff/sqlfluff/pull/4057) [@YilangHe](https://github.com/YilangHe)
* New rule L069: Consistent syntax for sql type casting [#3747](https://github.com/sqlfluff/sqlfluff/pull/3747) [@bolajiwahab](https://github.com/bolajiwahab)
* Postgres: Views and named notations [#4073](https://github.com/sqlfluff/sqlfluff/pull/4073) [@davetapley](https://github.com/davetapley)
* Switch reflow buffer from LintFix to LintResult [#4083](https://github.com/sqlfluff/sqlfluff/pull/4083) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Support parallel linting when many individual files specified [#4084](https://github.com/sqlfluff/sqlfluff/pull/4084) [@barrywhart](https://github.com/barrywhart)
* Rule: check number of columns in set operations match [#4028](https://github.com/sqlfluff/sqlfluff/pull/4028) [@erevear](https://github.com/erevear)
* Fix syntax in indentation sample code docs [#4087](https://github.com/sqlfluff/sqlfluff/pull/4087) [@PBalsdon](https://github.com/PBalsdon)
* Remove "mystery" binary file added in PR #2923 [#4088](https://github.com/sqlfluff/sqlfluff/pull/4088) [@barrywhart](https://github.com/barrywhart)
* Fix mypy issue with regex [#4097](https://github.com/sqlfluff/sqlfluff/pull/4097) [@barrywhart](https://github.com/barrywhart)
* Enable variable reference names to have leading underscore for snowflake dialect [#4098](https://github.com/sqlfluff/sqlfluff/pull/4098) [@gavin-tsang](https://github.com/gavin-tsang)
* Fix flake8 issue with segment_predicates.py [#4101](https://github.com/sqlfluff/sqlfluff/pull/4101) [@barrywhart](https://github.com/barrywhart)
* Fix bug in example rule plugin [#4103](https://github.com/sqlfluff/sqlfluff/pull/4103) [@barrywhart](https://github.com/barrywhart)
* Fix bug where L034 should ignore INSERT or "CREATE TABLE AS SELECT" with CTE [#4108](https://github.com/sqlfluff/sqlfluff/pull/4108) [@barrywhart](https://github.com/barrywhart)
* Postgres: Alter type rename value [#4100](https://github.com/sqlfluff/sqlfluff/pull/4100) [@greg-finley](https://github.com/greg-finley)
* Bug fix: dbt templater ignores .sqlfluff file encoding on Windows [#4109](https://github.com/sqlfluff/sqlfluff/pull/4109) [@barrywhart](https://github.com/barrywhart)
* Add initial Materialize dialect [#4112](https://github.com/sqlfluff/sqlfluff/pull/4112) [@bobbyiliev](https://github.com/bobbyiliev)
* L015: Handle COUNT(DISTINCT(col)) [#4110](https://github.com/sqlfluff/sqlfluff/pull/4110) [@barrywhart](https://github.com/barrywhart)
* [Snowflake] format type options extensions for copy_into_location [#4129](https://github.com/sqlfluff/sqlfluff/pull/4129) [@YilangHe](https://github.com/YilangHe)
* Fix tox arguments [#4144](https://github.com/sqlfluff/sqlfluff/pull/4144) [@greg-finley](https://github.com/greg-finley)
* [DB2] Fix parsing of string identifiers [#4134](https://github.com/sqlfluff/sqlfluff/pull/4134) [@borchero](https://github.com/borchero)
* BigQuery: Allow double quoted literal in export_option_list [#4126](https://github.com/sqlfluff/sqlfluff/pull/4126) [@yoichi](https://github.com/yoichi)
* Only upload 3 sets of test results to codecov (possible workaround for hanging builds) [#4147](https://github.com/sqlfluff/sqlfluff/pull/4147) [@barrywhart](https://github.com/barrywhart)
* SparkSQL: ILIKE [#4138](https://github.com/sqlfluff/sqlfluff/pull/4138) [@greg-finley](https://github.com/greg-finley)
* SparkSQL: Mark `AS` as optional keyword for CTE & CTS [#4127](https://github.com/sqlfluff/sqlfluff/pull/4127) [@ulixius9](https://github.com/ulixius9)
* Fix passenv to work with tox 4 [#4154](https://github.com/sqlfluff/sqlfluff/pull/4154) [@tunetheweb](https://github.com/tunetheweb)
* Allow deprecated --disable_progress_bar flag for fix command [#4151](https://github.com/sqlfluff/sqlfluff/pull/4151) [@pdebelak](https://github.com/pdebelak)
* Implement diff_quality_plugin using command-line rather than Python [#4148](https://github.com/sqlfluff/sqlfluff/pull/4148) [@barrywhart](https://github.com/barrywhart)
* L037: insert ASC just after column_reference [#4149](https://github.com/sqlfluff/sqlfluff/pull/4149) [@yoichi](https://github.com/yoichi)

## New Contributors
* [@srjonemed](https://github.com/srjonemed) made their first contribution in [#4026](https://github.com/sqlfluff/sqlfluff/pull/4026)
* [@ms32035](https://github.com/ms32035) made their first contribution in [#4066](https://github.com/sqlfluff/sqlfluff/pull/4066)
* [@davetapley](https://github.com/davetapley) made their first contribution in [#4073](https://github.com/sqlfluff/sqlfluff/pull/4073)
* [@PBalsdon](https://github.com/PBalsdon) made their first contribution in [#4087](https://github.com/sqlfluff/sqlfluff/pull/4087)
* [@gavin-tsang](https://github.com/gavin-tsang) made their first contribution in [#4098](https://github.com/sqlfluff/sqlfluff/pull/4098)
* [@bobbyiliev](https://github.com/bobbyiliev) made their first contribution in [#4112](https://github.com/sqlfluff/sqlfluff/pull/4112)
* [@ulixius9](https://github.com/ulixius9) made their first contribution in [#4127](https://github.com/sqlfluff/sqlfluff/pull/4127)

## [1.4.2] - 2022-11-13

## Highlights

This release is less about internals and much more about some quality of life
improvements and dialect changes. The most notable are:
- The introduction of a `sqlfluff render` command to preview the results of
  templated sql.
- Linting errors within templated loops should now only appear once in the
  linting output.
- Indentation around jinja `{% set %}` statements should now be more consistent.
- Linting errors around unparsable code are now more appropriately handled (with
  more to come soon on that front).
- Error messages when specified files aren't found are now more specific.

We've also got dialect improvements for Redshift, SOQL & SparkSQL.

## What’s Changed

* Fix type error in `get_rules` hook of plugin example [#4060](https://github.com/sqlfluff/sqlfluff/pull/4060) [@Samyak2](https://github.com/Samyak2)
* L003: Add missing "pragma: no cover" [#4058](https://github.com/sqlfluff/sqlfluff/pull/4058) [@barrywhart](https://github.com/barrywhart)
* Fix bug in sparksql SELECT statement termination at UNION #4050 [#4052](https://github.com/sqlfluff/sqlfluff/pull/4052) [@anna-azizian](https://github.com/anna-azizian)
* Deduplicate violations in the source space [#4041](https://github.com/sqlfluff/sqlfluff/pull/4041) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Use "docker compose", not "docker-compose" [#4055](https://github.com/sqlfluff/sqlfluff/pull/4055) [@barrywhart](https://github.com/barrywhart)
* Allow warnings for specific rules [#4053](https://github.com/sqlfluff/sqlfluff/pull/4053) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Better file not found error #1023 [#4051](https://github.com/sqlfluff/sqlfluff/pull/4051) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Filter out issues in unparsable sections [#4032](https://github.com/sqlfluff/sqlfluff/pull/4032) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake: ADD and DROP without COLUMN [#4049](https://github.com/sqlfluff/sqlfluff/pull/4049) [@greg-finley](https://github.com/greg-finley)
* Make render command [#4043](https://github.com/sqlfluff/sqlfluff/pull/4043) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Bump after_n_builds to 10 [#4046](https://github.com/sqlfluff/sqlfluff/pull/4046) [@greg-finley](https://github.com/greg-finley)
* Redshift: allows for parenthesis around FROM content [#3962](https://github.com/sqlfluff/sqlfluff/pull/3962) [@adam-tokarski](https://github.com/adam-tokarski)
* Update CI to use Python 3.11 [#4038](https://github.com/sqlfluff/sqlfluff/pull/4038) [@greg-finley](https://github.com/greg-finley)
* Classify self contained set statements as templated [#4034](https://github.com/sqlfluff/sqlfluff/pull/4034) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Date and Datetime literals in SOQL [#4037](https://github.com/sqlfluff/sqlfluff/pull/4037) [@alanmcruickshank](https://github.com/alanmcruickshank)
* mypy edits for 0.990 [#4035](https://github.com/sqlfluff/sqlfluff/pull/4035) [@alanmcruickshank](https://github.com/alanmcruickshank)
* sparksql: support for create/remove widget clause [#4021](https://github.com/sqlfluff/sqlfluff/pull/4021) [@Coola4kov](https://github.com/Coola4kov)
* Redshift CREATE EXTERNAL FUNCTION statement [#4011](https://github.com/sqlfluff/sqlfluff/pull/4011) [@rpr-ableton](https://github.com/rpr-ableton)
* Update Redshift bare functions [#4012](https://github.com/sqlfluff/sqlfluff/pull/4012) [@rpr-ableton](https://github.com/rpr-ableton)


## New Contributors
* [@Coola4kov](https://github.com/Coola4kov) made their first contribution in [#4021](https://github.com/sqlfluff/sqlfluff/pull/4021)
* [@anna-azizian](https://github.com/anna-azizian) made their first contribution in [#4052](https://github.com/sqlfluff/sqlfluff/pull/4052)

## [1.4.1] - 2022-10-31

## Highlights

This is a fix to the configuration migration from 1.4.0. In that release, the configuration
of leading/trailing operators would be migrated the wrong way around and precedence between
new and old configuration values behaved unexpectedly.

## What’s Changed

* Config precedence [#4007](https://github.com/sqlfluff/sqlfluff/pull/4007) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Redshift CREATE/ATTACH/DETACH/DROP RLS POLICY statements [#4004](https://github.com/sqlfluff/sqlfluff/pull/4004) [@rpr-ableton](https://github.com/rpr-ableton)
* Redshift: Add support for APPROXIMATE functions [#3997](https://github.com/sqlfluff/sqlfluff/pull/3997) [@rpr-ableton](https://github.com/rpr-ableton)
* hotfix to config migration [#4005](https://github.com/sqlfluff/sqlfluff/pull/4005) [@alanmcruickshank](https://github.com/alanmcruickshank)

## [1.4.0] - 2022-10-31

## Highlights

This release brings several internal changes, and acts as a prelude to 2.0.0 which
will be released fairly soon. In particular, the following config values have changed:
- `sqlfluff:rules:L007:operator_new_lines` has been changed to
  `sqlfluff:layout:type:binary_operator:line_position`.
- `sqlfluff:rules:comma_style` and `sqlfluff:rules:L019:comma_style` have both been
  consolidated into `sqlfluff:layout:type:comma:line_position`.

If any of these values have been set in your config, they will be automatically
translated to the new values at runtime, and a warning will be shown. To silence
the warning, update your config file to the new values. For more details on
configuring layout (including some changes yet to come in future versions)
see [the docs](https://docs.sqlfluff.com/en/latest/layout.html#configuring-layout).

These changes are driven by underlying centralisation in the routines which control
layout. While for this release, no breaking changes are expected - you may find
slight differences in how SQLFluff handles edge cases. We believe in the majority
of cases these are _more_ consistent, but if you find any which are problematic
then do post an issue on GitHub as usual.

Other highlights from this release:
- Better dbt supportfor graph nodes and avoiding dependency conflicts.
- Numerous dialect improvements to T-SQL, MySQL, SparkSQL, SQLite, Athena
  Snowflake, Hive, Postgres & Databricks.

There have also been first time contributions from **10 new contributors**! 🎉🎉🎉


## What’s Changed

* Snowflake partition nonreserved keyword [#3972](https://github.com/sqlfluff/sqlfluff/pull/3972) [@YilangHe](https://github.com/YilangHe)
* Hive: Add support for EXCHANGE PARTITION in ALTER TABLE [#3991](https://github.com/sqlfluff/sqlfluff/pull/3991) [@nahuelverdugo](https://github.com/nahuelverdugo)
* Resolve parse error on multiple bracketed statements [#3994](https://github.com/sqlfluff/sqlfluff/pull/3994) [@yoichi](https://github.com/yoichi)
* Enable parsing of CLONE keyword in bigquery dialect [#3984](https://github.com/sqlfluff/sqlfluff/pull/3984) [@realLyans](https://github.com/realLyans)
* BigQuery: allow nesting of SetExpressionSegment [#3990](https://github.com/sqlfluff/sqlfluff/pull/3990) [@yoichi](https://github.com/yoichi)
* feat(clickhouse): Support non-standard CREATE TABLE statement [#3986](https://github.com/sqlfluff/sqlfluff/pull/3986) [@tomasfarias](https://github.com/tomasfarias)
* Fix Windows CI check [#3992](https://github.com/sqlfluff/sqlfluff/pull/3992) [@greg-finley](https://github.com/greg-finley)
* Snowflake tag reference segment [#3985](https://github.com/sqlfluff/sqlfluff/pull/3985) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Fix Jinja templater issue where undefined callable threw an exception [#3982](https://github.com/sqlfluff/sqlfluff/pull/3982) [@barrywhart](https://github.com/barrywhart)
* Reflow Documentation V1 [#3970](https://github.com/sqlfluff/sqlfluff/pull/3970) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Allow lambda argument columns to be unqualified [#3971](https://github.com/sqlfluff/sqlfluff/pull/3971) [@olagjo](https://github.com/olagjo)
* document inline configuration [#3981](https://github.com/sqlfluff/sqlfluff/pull/3981) [@alanmcruickshank](https://github.com/alanmcruickshank)
* [BUGFIX] Changing cwd temporarily on manifest load as dbt is not using project_dir to read/write target folder [#3979](https://github.com/sqlfluff/sqlfluff/pull/3979) [@barrywhart](https://github.com/barrywhart)
* Fix type annotation of user_rules in `Linter` [#3977](https://github.com/sqlfluff/sqlfluff/pull/3977) [@Samyak2](https://github.com/Samyak2)
* Unpin `markupsafe` [#3967](https://github.com/sqlfluff/sqlfluff/pull/3967) [@judahrand](https://github.com/judahrand)
* Snowflake frame clause variables [#3969](https://github.com/sqlfluff/sqlfluff/pull/3969) [@WittierDinosaur](https://github.com/WittierDinosaur)
* SparkSQL: added support for : (colon sign) operator (Databricks SQL) [#3956](https://github.com/sqlfluff/sqlfluff/pull/3956) [@karabulute](https://github.com/karabulute)
* Athena: Add support for using underscore aliases [#3965](https://github.com/sqlfluff/sqlfluff/pull/3965) [@hectcastro](https://github.com/hectcastro)
* Snowflake: ALTER TABLE constraint actions [#3959](https://github.com/sqlfluff/sqlfluff/pull/3959) [@erevear](https://github.com/erevear)
* MySQL: Support REPLACE statement [#3964](https://github.com/sqlfluff/sqlfluff/pull/3964) [@yoichi](https://github.com/yoichi)
* TSQL: Add support for UPDATE STATISTICS option FULLSCAN [#3950](https://github.com/sqlfluff/sqlfluff/pull/3950) [@hectcastro](https://github.com/hectcastro)
* ANSI: fixed typos in docstrings and comments [#3953](https://github.com/sqlfluff/sqlfluff/pull/3953) [@karabulute](https://github.com/karabulute)
* Postgres: ALTER PROCEDURE [#3949](https://github.com/sqlfluff/sqlfluff/pull/3949) [@krokofant](https://github.com/krokofant)
* T-SQL: Allow arbitrary expressions in PARTITION BY clause [#3939](https://github.com/sqlfluff/sqlfluff/pull/3939) [@borchero](https://github.com/borchero)
* Enable dumping of performance information to csv. [#3937](https://github.com/sqlfluff/sqlfluff/pull/3937) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Consolidate comma style configs [#3945](https://github.com/sqlfluff/sqlfluff/pull/3945) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Adding missing KeywordSegments for different file types in Athena dialect [#3898](https://github.com/sqlfluff/sqlfluff/pull/3898) [@CommonCrisis](https://github.com/CommonCrisis)
* Add templated block uuids [#3936](https://github.com/sqlfluff/sqlfluff/pull/3936) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Load the full dbt manifest [#3926](https://github.com/sqlfluff/sqlfluff/pull/3926) [@davajm](https://github.com/davajm)
* MySQL: Support optional "IF NOT EXISTS" with CREATE TRIGGER [#3943](https://github.com/sqlfluff/sqlfluff/pull/3943) [@yoichi](https://github.com/yoichi)
* T-SQL: Allow to parse SYNONYM statements [#3941](https://github.com/sqlfluff/sqlfluff/pull/3941) [@borchero](https://github.com/borchero)
* Hive: Add support for LATERAL VIEW clause [#3935](https://github.com/sqlfluff/sqlfluff/pull/3935) [@hectcastro](https://github.com/hectcastro)
* Fix crash in L042 on "UNION" or other "set" queries [#3931](https://github.com/sqlfluff/sqlfluff/pull/3931) [@barrywhart](https://github.com/barrywhart)
* Refactor Lexer: Split apart elements_to_segments and refine placement of meta segments. [#3925](https://github.com/sqlfluff/sqlfluff/pull/3925) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add INSERT INTO <> DEFAULT VALUES to ANSI SQL and T-SQL [#3934](https://github.com/sqlfluff/sqlfluff/pull/3934) [@borchero](https://github.com/borchero)
* Break apart reflow classes and extract methods [#3919](https://github.com/sqlfluff/sqlfluff/pull/3919) [@alanmcruickshank](https://github.com/alanmcruickshank)
* T-SQL: Fix indendentation of OUTER APPLY [#3932](https://github.com/sqlfluff/sqlfluff/pull/3932) [@borchero](https://github.com/borchero)
* MySQL: Fix create trigger [#3928](https://github.com/sqlfluff/sqlfluff/pull/3928) [@adam-tokarski](https://github.com/adam-tokarski)
* SparkSQL: Fixed bug with `QUALIFY` usage without `WHERE` clause (applies also for Databricks dialect) [#3930](https://github.com/sqlfluff/sqlfluff/pull/3930) [@karabulute](https://github.com/karabulute)
* T-SQL: Allow specifying join hints [#3921](https://github.com/sqlfluff/sqlfluff/pull/3921) [@borchero](https://github.com/borchero)
* SQLite: Add support for table-level CHECK constraint [#3923](https://github.com/sqlfluff/sqlfluff/pull/3923) [@hectcastro](https://github.com/hectcastro)
* sparksql: added * EXCEPT for SELECT clause [#3922](https://github.com/sqlfluff/sqlfluff/pull/3922) [@adam-tokarski](https://github.com/adam-tokarski)
* Map old configs to new configs [#3915](https://github.com/sqlfluff/sqlfluff/pull/3915) [@alanmcruickshank](https://github.com/alanmcruickshank)
* [issue_3794] allow to use 'usage' as identifier for postgres [#3914](https://github.com/sqlfluff/sqlfluff/pull/3914) [@adam-tokarski](https://github.com/adam-tokarski)
* `DATABRICKS`: Add Support for Delta Live Tables (DLT) Syntax [#3899](https://github.com/sqlfluff/sqlfluff/pull/3899) [@R7L208](https://github.com/R7L208)
* Postgres Revoke fix [#3912](https://github.com/sqlfluff/sqlfluff/pull/3912) [@greg-finley](https://github.com/greg-finley)
* fix: Click output to stderr on errors [#3902](https://github.com/sqlfluff/sqlfluff/pull/3902) [@KingMichaelPark](https://github.com/KingMichaelPark)
* fix issue with empty enum for postgres [#3910](https://github.com/sqlfluff/sqlfluff/pull/3910) [@adam-tokarski](https://github.com/adam-tokarski)
* feat: Optional numerics for postgres arrays [#3903](https://github.com/sqlfluff/sqlfluff/pull/3903) [@KingMichaelPark](https://github.com/KingMichaelPark)
* fix(test): Return ParseExample namedtuple in get_parse_fixtures [#3911](https://github.com/sqlfluff/sqlfluff/pull/3911) [@tomasfarias](https://github.com/tomasfarias)
* Fix typos [#3901](https://github.com/sqlfluff/sqlfluff/pull/3901) [@kianmeng](https://github.com/kianmeng)
* provide custom DeprecatedOption [#3904](https://github.com/sqlfluff/sqlfluff/pull/3904) [@adam-tokarski](https://github.com/adam-tokarski)
* fix(redshift): Allow keywords in qualified references [#3905](https://github.com/sqlfluff/sqlfluff/pull/3905) [@tomasfarias](https://github.com/tomasfarias)
* Reflow centralisation 2: Rebreak (operators & commas) [#3847](https://github.com/sqlfluff/sqlfluff/pull/3847) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Bring L008 into reflow work [#3908](https://github.com/sqlfluff/sqlfluff/pull/3908) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Snowflake: Create network policy ip lists [#3888](https://github.com/sqlfluff/sqlfluff/pull/3888) [@greg-finley](https://github.com/greg-finley)
* MySQL: Implement (key_part, ...) in index definitions [#3887](https://github.com/sqlfluff/sqlfluff/pull/3887) [@yoichi](https://github.com/yoichi)
* Reflow centralisation 1: Scope + Respace [#3824](https://github.com/sqlfluff/sqlfluff/pull/3824) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Update github badge and add docker badge [#3884](https://github.com/sqlfluff/sqlfluff/pull/3884) [@alanmcruickshank](https://github.com/alanmcruickshank)


## New Contributors
* [@kianmeng](https://github.com/kianmeng) made their first contribution in [#3901](https://github.com/sqlfluff/sqlfluff/pull/3901)
* [@KingMichaelPark](https://github.com/KingMichaelPark) made their first contribution in [#3903](https://github.com/sqlfluff/sqlfluff/pull/3903)
* [@hectcastro](https://github.com/hectcastro) made their first contribution in [#3923](https://github.com/sqlfluff/sqlfluff/pull/3923)
* [@karabulute](https://github.com/karabulute) made their first contribution in [#3930](https://github.com/sqlfluff/sqlfluff/pull/3930)
* [@davajm](https://github.com/davajm) made their first contribution in [#3926](https://github.com/sqlfluff/sqlfluff/pull/3926)
* [@CommonCrisis](https://github.com/CommonCrisis) made their first contribution in [#3898](https://github.com/sqlfluff/sqlfluff/pull/3898)
* [@krokofant](https://github.com/krokofant) made their first contribution in [#3949](https://github.com/sqlfluff/sqlfluff/pull/3949)
* [@Samyak2](https://github.com/Samyak2) made their first contribution in [#3977](https://github.com/sqlfluff/sqlfluff/pull/3977)
* [@realLyans](https://github.com/realLyans) made their first contribution in [#3984](https://github.com/sqlfluff/sqlfluff/pull/3984)
* [@nahuelverdugo](https://github.com/nahuelverdugo) made their first contribution in [#3991](https://github.com/sqlfluff/sqlfluff/pull/3991)
* [@YilangHe](https://github.com/YilangHe) made their first contribution in [#3972](https://github.com/sqlfluff/sqlfluff/pull/3972)

## [1.3.2] - 2022-09-27

## Highlights

This is primarily a release for dialect fixes and improvements with additions
and changes to TSQL, Snowflake, MySQL & Redshift. The other changes of note are:
1. Support for warnings when users set old removed config values. This supports
   future change work by allowing a mechanism to warn if they are used.
2. Improvements to the fix routines for L014 and L042 to handle some trickier
   cases.

## What’s Changed

* Add CreateUserSegment for Snowflake dialect [#3880](https://github.com/sqlfluff/sqlfluff/pull/3880) [@Gal40n04ek](https://github.com/Gal40n04ek)
* raw_segments_with_ancestors [#3878](https://github.com/sqlfluff/sqlfluff/pull/3878) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Adjust TSQL Operators [#3877](https://github.com/sqlfluff/sqlfluff/pull/3877) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Refactor path_to [#3875](https://github.com/sqlfluff/sqlfluff/pull/3875) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Support Removed warning on configs [#3874](https://github.com/sqlfluff/sqlfluff/pull/3874) [@alanmcruickshank](https://github.com/alanmcruickshank)
* MySQL: Support column-path operator for JSON type [#3864](https://github.com/sqlfluff/sqlfluff/pull/3864) [@yoichi](https://github.com/yoichi)
* T-SQL: ALTER FUNCTION/PROCEDURE/VIEW parsing [#3867](https://github.com/sqlfluff/sqlfluff/pull/3867) [@differgroup](https://github.com/differgroup)
* MySQL: Support hexadecimal literals and bit value literals [#3869](https://github.com/sqlfluff/sqlfluff/pull/3869) [@yoichi](https://github.com/yoichi)
* MySQL: Treat double quotes the same as single quotes [#3871](https://github.com/sqlfluff/sqlfluff/pull/3871) [@yoichi](https://github.com/yoichi)
* Snowflake: COMMIT WORK [#3862](https://github.com/sqlfluff/sqlfluff/pull/3862) [@rglbr](https://github.com/rglbr)
* Snowflake: AlterShareStatementSegment and CreateDatabaseFromShareStatementSegment [#3858](https://github.com/sqlfluff/sqlfluff/pull/3858) [@moreaupascal56](https://github.com/moreaupascal56)
* MySQL: Add CREATE/ALTER VIEW [#3859](https://github.com/sqlfluff/sqlfluff/pull/3859) [@wfelipew](https://github.com/wfelipew)
* Redshift: CREATE TABLE LIKE enhancements [#3853](https://github.com/sqlfluff/sqlfluff/pull/3853) [@greg-finley](https://github.com/greg-finley)
* L014 leading underscore capitalization inference fix [#3841](https://github.com/sqlfluff/sqlfluff/pull/3841) [@j-svensmark](https://github.com/j-svensmark)
* MySQL: Add extended DROP TRIGGER functionality [#3846](https://github.com/sqlfluff/sqlfluff/pull/3846) [@yoichi](https://github.com/yoichi)
* Allow standalone aliases in L027 [#3848](https://github.com/sqlfluff/sqlfluff/pull/3848) [@olagjo](https://github.com/olagjo)
* L042: Enable autofix for some tricky cases [#3700](https://github.com/sqlfluff/sqlfluff/pull/3700) [@barrywhart](https://github.com/barrywhart)
* Snowflake: CREATE FUNCTION IF NOT EXISTS [#3845](https://github.com/sqlfluff/sqlfluff/pull/3845) [@greg-finley](https://github.com/greg-finley)
* ignore functions with more than one element ... [#3792](https://github.com/sqlfluff/sqlfluff/pull/3792) [@fmms](https://github.com/fmms)
* MySQL: support remaining constraint parts of CREATE/ALTER TABLE [#3827](https://github.com/sqlfluff/sqlfluff/pull/3827) [@yoichi](https://github.com/yoichi)

## New Contributors

* [@olagjo](https://github.com/olagjo) made their first contribution in [#3848](https://github.com/sqlfluff/sqlfluff/pull/3848)
* [@j-svensmark](https://github.com/j-svensmark) made their first contribution in [#3841](https://github.com/sqlfluff/sqlfluff/pull/3841)
* [@wfelipew](https://github.com/wfelipew) made their first contribution in [#3859](https://github.com/sqlfluff/sqlfluff/pull/3859)
* [@moreaupascal56](https://github.com/moreaupascal56) made their first contribution in [#3858](https://github.com/sqlfluff/sqlfluff/pull/3858)
* [@rglbr](https://github.com/rglbr) made their first contribution in [#3862](https://github.com/sqlfluff/sqlfluff/pull/3862)
* [@differgroup](https://github.com/differgroup) made their first contribution in [#3867](https://github.com/sqlfluff/sqlfluff/pull/3867)

## [1.3.1] - 2022-09-09

## Highlights

* More refactoring of parse structures in preparation for upcoming refactor of
  formatting/whitespace rules.
* Fixes some bugs in L003 (indentation).
* New config flag `large_file_skip_byte_limit` which applies **prior to**
  loading the file.

## What’s Changed

* Snowflake: Fix syntax errors in tests [#3834](https://github.com/sqlfluff/sqlfluff/pull/3834) [@JamesRTaylor](https://github.com/JamesRTaylor)
* Add support for additional magic methods on DummyUndefined [#3835](https://github.com/sqlfluff/sqlfluff/pull/3835) [@barrywhart](https://github.com/barrywhart)
* MySQL: support variable assignments by assignment operator := [#3829](https://github.com/sqlfluff/sqlfluff/pull/3829) [@yoichi](https://github.com/yoichi)
* MYSQL: improve lexing for single-quoted strings [#3831](https://github.com/sqlfluff/sqlfluff/pull/3831) [@mdahlman](https://github.com/mdahlman)
* MySQL: More support for index definition in CREATE TABLE [#3826](https://github.com/sqlfluff/sqlfluff/pull/3826) [@yoichi](https://github.com/yoichi)
* Typed matching and ripping out the rest of .name [#3819](https://github.com/sqlfluff/sqlfluff/pull/3819) [@alanmcruickshank](https://github.com/alanmcruickshank)
* sparksql dialect to support lambda expressions (->) [#3821](https://github.com/sqlfluff/sqlfluff/pull/3821) [@juhoautio](https://github.com/juhoautio)
* Fixed broken main branch [#3825](https://github.com/sqlfluff/sqlfluff/pull/3825) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Enable file name logging for multi-files w/ --show-lint-violations flag [#3788](https://github.com/sqlfluff/sqlfluff/pull/3788) [@thechopkins](https://github.com/thechopkins)
* Take database and schema out of Snowflake reserved keywords list [#3818](https://github.com/sqlfluff/sqlfluff/pull/3818) [@NiallRees](https://github.com/NiallRees)
* Remove a chunk of name references [#3814](https://github.com/sqlfluff/sqlfluff/pull/3814) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix typo in Snowflake dialect  [#3813](https://github.com/sqlfluff/sqlfluff/pull/3813) [@Gal40n04ek](https://github.com/Gal40n04ek)
* Allow the use of libraries in macro definitions [#3803](https://github.com/sqlfluff/sqlfluff/pull/3803) [@bjgbeelen](https://github.com/bjgbeelen)
* Indentation fixes and rule logging improvements [#3808](https://github.com/sqlfluff/sqlfluff/pull/3808) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fixes a recursion error in  JinjaTemplater handling of undefined values [#3809](https://github.com/sqlfluff/sqlfluff/pull/3809) [@barrywhart](https://github.com/barrywhart)
* Snowflake: extend `GRANT` syntax [#3807](https://github.com/sqlfluff/sqlfluff/pull/3807) [@Gal40n04ek](https://github.com/Gal40n04ek)
* add warehouse_type in snowflake dialect [#3805](https://github.com/sqlfluff/sqlfluff/pull/3805) [@Gal40n04ek](https://github.com/Gal40n04ek)
* add Create Notification Integration syntax [#3801](https://github.com/sqlfluff/sqlfluff/pull/3801) [@Gal40n04ek](https://github.com/Gal40n04ek)
* T-SQL: fix parsing PARTITION BY NULL in window function [#3790](https://github.com/sqlfluff/sqlfluff/pull/3790) [@fmms](https://github.com/fmms)
* SparkSQL: Update L014 rule to not flag Delta Change Data Feed Session & Table Property [#3689](https://github.com/sqlfluff/sqlfluff/pull/3689) [@R7L208](https://github.com/R7L208)
* Snowflake: OVER (ORDER BY) clause required for first_value (fixes #3797) [#3798](https://github.com/sqlfluff/sqlfluff/pull/3798) [@JamesRTaylor](https://github.com/JamesRTaylor)
* add Alter Pipe syntax for snowflake dialect [#3796](https://github.com/sqlfluff/sqlfluff/pull/3796) [@Gal40n04ek](https://github.com/Gal40n04ek)
* BigQuery: Parse WEEK(<WEEKDAY>) in date_part [#3787](https://github.com/sqlfluff/sqlfluff/pull/3787) [@yoichi](https://github.com/yoichi)
* Postgres: Support setting user properties using intrinsic ON & OFF values [#3793](https://github.com/sqlfluff/sqlfluff/pull/3793) [@chris-codaio](https://github.com/chris-codaio)
* extend SF dialect for File Format statements [#3774](https://github.com/sqlfluff/sqlfluff/pull/3774) [@Gal40n04ek](https://github.com/Gal40n04ek)
* Add QUALIFY to SparkSQL dialect [#3778](https://github.com/sqlfluff/sqlfluff/pull/3778) [@ThijsKoot](https://github.com/ThijsKoot)
* fix regex for S3Path [#3782](https://github.com/sqlfluff/sqlfluff/pull/3782) [@Gal40n04ek](https://github.com/Gal40n04ek)
* Snowflake: add Optional parameter ERROR INTEGRATION for PIPE [#3785](https://github.com/sqlfluff/sqlfluff/pull/3785) [@Gal40n04ek](https://github.com/Gal40n04ek)
* Add a file size check in bytes [#3770](https://github.com/sqlfluff/sqlfluff/pull/3770) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Require importlib_metadata >=1.0.0 [#3769](https://github.com/sqlfluff/sqlfluff/pull/3769) [@alanmcruickshank](https://github.com/alanmcruickshank)

## New Contributors

* [@Gal40n04ek](https://github.com/Gal40n04ek) made their first contribution in [#3785](https://github.com/sqlfluff/sqlfluff/pull/3785)
* [@ThijsKoot](https://github.com/ThijsKoot) made their first contribution in [#3778](https://github.com/sqlfluff/sqlfluff/pull/3778)
* [@chris-codaio](https://github.com/chris-codaio) made their first contribution in [#3793](https://github.com/sqlfluff/sqlfluff/pull/3793)
* [@JamesRTaylor](https://github.com/JamesRTaylor) made their first contribution in [#3798](https://github.com/sqlfluff/sqlfluff/pull/3798)
* [@fmms](https://github.com/fmms) made their first contribution in [#3790](https://github.com/sqlfluff/sqlfluff/pull/3790)
* [@bjgbeelen](https://github.com/bjgbeelen) made their first contribution in [#3803](https://github.com/sqlfluff/sqlfluff/pull/3803)
* [@thechopkins](https://github.com/thechopkins) made their first contribution in [#3788](https://github.com/sqlfluff/sqlfluff/pull/3788)

## [1.3.0] - 2022-08-21

## Highlights

This release brings several potentially breaking changes to the underlying parse tree. For
users of the cli tool in a linting context you should notice no change. If however
your application relies on the structure of the SQLFluff parse tree or the naming of certain
elements within the yaml format, then this may not be a drop-in replacement. Specifically:
- The addition of a new `end_of_file` meta segment at the end of the parse structure.
- The addition of a `template_loop` meta segment to signify a jump backward in the source
  file within a loop structure (e.g. a jinja for loop).
- Much more specific types on some raw segments, in particular `identifier` and `literal`
  type segments will now appear in the parse tree with their more specific type (which
  used to be called `name`) e.g. `naked_identifier`, `quoted_identifier`, `numeric_literal` etc...

If using the python api, the _parent_ type (such as `identifier`) will still register if
you call `.is_type("identifier")`, as this function checks all inherited types. However the
eventual type returned by `.get_type()` will now be (in most cases) what used to be accessible
at `.name`. The `name` attribute will be deprecated in a future release.

Other highlights:
* New command-line option `--show-lint-violations` to show details on unfixable errors when
  running `sqlfluff fix`.
* Improved consistency of process exit codes.
* Short CLI options for many common options.
* Jinja templater: When `--ignore=templating` is enabled, undefined Jinja variables now take
  on "reasonable" default values rather than blank string (`""`). This can streamline initial
  rollout of SQLFluff by reducing or eliminating the need to configure templater variables.

There are also a _ton_ of other features and bug fixes in this release, including first-time
contributions from **11 new contributors**! 🎉

## What’s Changed

* T-SQL: ALTER TABLE DROP COLUMN [#3749](https://github.com/sqlfluff/sqlfluff/pull/3749) [@greg-finley](https://github.com/greg-finley)
* Add "# pragma: no cover" to work around sporadic, spurious coverage failure [#3767](https://github.com/sqlfluff/sqlfluff/pull/3767) [@barrywhart](https://github.com/barrywhart)
* Add end_of_file and template_loop markers [#3766](https://github.com/sqlfluff/sqlfluff/pull/3766) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Provide usage examples for new users [#3765](https://github.com/sqlfluff/sqlfluff/pull/3765) [@sirlark](https://github.com/sirlark)
* SQLite: deferrable in create table statement [#3757](https://github.com/sqlfluff/sqlfluff/pull/3757) [@RossOkuno](https://github.com/RossOkuno)
* When ignore=templating and fix_even_unparsable=True, provide defaults for missing vars [#3753](https://github.com/sqlfluff/sqlfluff/pull/3753) [@barrywhart](https://github.com/barrywhart)
* BigQuery: Support Materialized Views [#3759](https://github.com/sqlfluff/sqlfluff/pull/3759) [@yoichi](https://github.com/yoichi)
* Enhance L062 to ignore blocked words in comments [#3754](https://github.com/sqlfluff/sqlfluff/pull/3754) [@tunetheweb](https://github.com/tunetheweb)
* Fix bug where undefined Jinja variable in macro file crashes linter [#3751](https://github.com/sqlfluff/sqlfluff/pull/3751) [@barrywhart](https://github.com/barrywhart)
* Migrate analysis, functional and testing to utils [#3743](https://github.com/sqlfluff/sqlfluff/pull/3743) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Build out rule crawling mechanisms [#3717](https://github.com/sqlfluff/sqlfluff/pull/3717) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add current_timestamp to Redshift as a bare function [#3741](https://github.com/sqlfluff/sqlfluff/pull/3741) [@RossOkuno](https://github.com/RossOkuno)
* BigQuery: Fix parsing parameterized data types [#3735](https://github.com/sqlfluff/sqlfluff/pull/3735) [@yoichi](https://github.com/yoichi)
* Change MySQL Create Statement Equals Segment to Optional [#3730](https://github.com/sqlfluff/sqlfluff/pull/3730) [@keyem4251](https://github.com/keyem4251)
* SQLite: add parsing of INSERT statement [#3734](https://github.com/sqlfluff/sqlfluff/pull/3734) [@imrehg](https://github.com/imrehg)
* SPARKSQL: Support Delta Lake Drop Column Clause in `ALTER TABLE` [#3727](https://github.com/sqlfluff/sqlfluff/pull/3727) [@R7L208](https://github.com/R7L208)
* Add short versions of several cli options [#3732](https://github.com/sqlfluff/sqlfluff/pull/3732) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Build out type hints in Grammars [#3718](https://github.com/sqlfluff/sqlfluff/pull/3718) [@alanmcruickshank](https://github.com/alanmcruickshank)
* dbt 1.3.0 compatibility [#3708](https://github.com/sqlfluff/sqlfluff/pull/3708) [@edgarrmondragon](https://github.com/edgarrmondragon)
* Revise no cover direction and remove unused code. [#3723](https://github.com/sqlfluff/sqlfluff/pull/3723) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Update broken flattr link [#3720](https://github.com/sqlfluff/sqlfluff/pull/3720) [@alanmcruickshank](https://github.com/alanmcruickshank)
* BigQuery: remove `key` from unreserved keywords list [#3719](https://github.com/sqlfluff/sqlfluff/pull/3719) [@sabrikaragonen](https://github.com/sabrikaragonen)
* Bigquery reset primary and foreign keys [#3714](https://github.com/sqlfluff/sqlfluff/pull/3714) [@sabrikaragonen](https://github.com/sabrikaragonen)
* Name Deprecation (Part 1) [#3701](https://github.com/sqlfluff/sqlfluff/pull/3701) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Teradata: Add two TdTableConstraints [#3690](https://github.com/sqlfluff/sqlfluff/pull/3690) [@greg-finley](https://github.com/greg-finley)
* Redshift: support expressions in array accessors [#3706](https://github.com/sqlfluff/sqlfluff/pull/3706) [@chronitis](https://github.com/chronitis)
* Handle logging issues at teardown [#3703](https://github.com/sqlfluff/sqlfluff/pull/3703) [@alanmcruickshank](https://github.com/alanmcruickshank)
* L028, L032: Fix bug where fixes were copying templated table names [#3699](https://github.com/sqlfluff/sqlfluff/pull/3699) [@barrywhart](https://github.com/barrywhart)
* L042: Autofix sometimes results in "fix looping", hitting the linter "loop limit" [#3697](https://github.com/sqlfluff/sqlfluff/pull/3697) [@barrywhart](https://github.com/barrywhart)
* L042: Address corner cases where fix corrupts the SQL [#3694](https://github.com/sqlfluff/sqlfluff/pull/3694) [@barrywhart](https://github.com/barrywhart)
* T-SQL: Properly parse collation names [#3686](https://github.com/sqlfluff/sqlfluff/pull/3686) [@borchero](https://github.com/borchero)
* Allow escaping single quotes in single-quoted literal with '' [#3682](https://github.com/sqlfluff/sqlfluff/pull/3682) [@pdebelak](https://github.com/pdebelak)
* T-SQL: Fix indentation after JOIN/APPLY clauses with no ON statement [#3684](https://github.com/sqlfluff/sqlfluff/pull/3684) [@borchero](https://github.com/borchero)
* T-SQL: Parse `DATEPART` date type as date type instead of column name [#3681](https://github.com/sqlfluff/sqlfluff/pull/3681) [@borchero](https://github.com/borchero)
* T-SQL: Allow `COLLATE` clause in `JOIN` conditions [#3680](https://github.com/sqlfluff/sqlfluff/pull/3680) [@borchero](https://github.com/borchero)
* T-SQL: Fix parsing of CREATE VIEW statements with column name syntax [#3669](https://github.com/sqlfluff/sqlfluff/pull/3669) [@borchero](https://github.com/borchero)
* Fix typo in github issue template [#3674](https://github.com/sqlfluff/sqlfluff/pull/3674) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add Athena issue label [#3676](https://github.com/sqlfluff/sqlfluff/pull/3676) [@greg-finley](https://github.com/greg-finley)
* Set issue dialect labels via Github Actions [#3666](https://github.com/sqlfluff/sqlfluff/pull/3666) [@greg-finley](https://github.com/greg-finley)
* Allow configuration of processes from config [#3662](https://github.com/sqlfluff/sqlfluff/pull/3662) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Reposition before recursion in fixes to avoid internal error [#3658](https://github.com/sqlfluff/sqlfluff/pull/3658) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Use UUIDs for matching [#3661](https://github.com/sqlfluff/sqlfluff/pull/3661) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Postgres: Add dialect-specific bare functions [#3660](https://github.com/sqlfluff/sqlfluff/pull/3660) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: Add `CALL` Support [#3659](https://github.com/sqlfluff/sqlfluff/pull/3659) [@WittierDinosaur](https://github.com/WittierDinosaur)
* ANSI - Add support for `INTERSECT ALL` and `EXCEPT ALL` [#3657](https://github.com/sqlfluff/sqlfluff/pull/3657) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Option to show errors on fix [#3610](https://github.com/sqlfluff/sqlfluff/pull/3610) [@chaimt](https://github.com/chaimt)
* L042: Fix internal error "Attempted to make a parent marker from multiple files" [#3655](https://github.com/sqlfluff/sqlfluff/pull/3655) [@barrywhart](https://github.com/barrywhart)
* L026: Add support for `merge_statement` [#3654](https://github.com/sqlfluff/sqlfluff/pull/3654) [@barrywhart](https://github.com/barrywhart)
* Add handling for Redshift `CONVERT` function data type argument [#3653](https://github.com/sqlfluff/sqlfluff/pull/3653) [@pdebelak](https://github.com/pdebelak)
* Deduplicate files before and during templating [#3629](https://github.com/sqlfluff/sqlfluff/pull/3629) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Rationalise Rule Imports [#3631](https://github.com/sqlfluff/sqlfluff/pull/3631) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Handle Jinja `{% call ... %}` blocks [#3648](https://github.com/sqlfluff/sqlfluff/pull/3648) [@barrywhart](https://github.com/barrywhart)
* SPARKSQL: Add Delta Lake Constraints syntax to `ALTER TABLE` [#3643](https://github.com/sqlfluff/sqlfluff/pull/3643) [@R7L208](https://github.com/R7L208)
* Redshift: syntax for array unnesting with index [#3646](https://github.com/sqlfluff/sqlfluff/pull/3646) [@chronitis](https://github.com/chronitis)
* Snowflake - `ALTER TABLE IF EXISTS` and `WHEN SYSTEM$STREAM_HAS_DATA()` [#3641](https://github.com/sqlfluff/sqlfluff/pull/3641) [@chrisalexeev](https://github.com/chrisalexeev)
* L057: In BigQuery, allow hyphens by default [#3645](https://github.com/sqlfluff/sqlfluff/pull/3645) [@barrywhart](https://github.com/barrywhart)
* Better messages for partial indentation in L003 [#3634](https://github.com/sqlfluff/sqlfluff/pull/3634) [@pdebelak](https://github.com/pdebelak)
* Add `INTEGER` to `PrimitiveTypeSegment` for Sparksql [#3624](https://github.com/sqlfluff/sqlfluff/pull/3624) [@ciwassano](https://github.com/ciwassano)
* Bump version in gettingstarted.rst via the release script [#3642](https://github.com/sqlfluff/sqlfluff/pull/3642) [@greg-finley](https://github.com/greg-finley)
* Improve handling of BigQuery hyphenated table names [#3638](https://github.com/sqlfluff/sqlfluff/pull/3638) [@barrywhart](https://github.com/barrywhart)
* update sqlfluff version in gettingstareted.rst [#3639](https://github.com/sqlfluff/sqlfluff/pull/3639) [@keyem4251](https://github.com/keyem4251)
* L016: Ignore jinja comments if `ignore_comment_clauses=True` [#3637](https://github.com/sqlfluff/sqlfluff/pull/3637) [@barrywhart](https://github.com/barrywhart)
* Add errors for redundant definitions. [#3626](https://github.com/sqlfluff/sqlfluff/pull/3626) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Object Literals [#3620](https://github.com/sqlfluff/sqlfluff/pull/3620) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Dialect Crumbs [#3625](https://github.com/sqlfluff/sqlfluff/pull/3625) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Consistent return codes [#3608](https://github.com/sqlfluff/sqlfluff/pull/3608) [@alanmcruickshank](https://github.com/alanmcruickshank)


## New Contributors
* [@keyem4251](https://github.com/keyem4251) made their first contribution in [#3639](https://github.com/sqlfluff/sqlfluff/pull/3639)
* [@ciwassano](https://github.com/ciwassano) made their first contribution in [#3624](https://github.com/sqlfluff/sqlfluff/pull/3624)
* [@chronitis](https://github.com/chronitis) made their first contribution in [#3646](https://github.com/sqlfluff/sqlfluff/pull/3646)
* [@chaimt](https://github.com/chaimt) made their first contribution in [#3610](https://github.com/sqlfluff/sqlfluff/pull/3610)
* [@borchero](https://github.com/borchero) made their first contribution in [#3669](https://github.com/sqlfluff/sqlfluff/pull/3669)
* [@sabrikaragonen](https://github.com/sabrikaragonen) made their first contribution in [#3714](https://github.com/sqlfluff/sqlfluff/pull/3714)
* [@edgarrmondragon](https://github.com/edgarrmondragon) made their first contribution in [#3708](https://github.com/sqlfluff/sqlfluff/pull/3708)
* [@imrehg](https://github.com/imrehg) made their first contribution in [#3734](https://github.com/sqlfluff/sqlfluff/pull/3734)
* [@yoichi](https://github.com/yoichi) made their first contribution in [#3735](https://github.com/sqlfluff/sqlfluff/pull/3735)
* [@RossOkuno](https://github.com/RossOkuno) made their first contribution in [#3741](https://github.com/sqlfluff/sqlfluff/pull/3741)
* [@sirlark](https://github.com/sirlark) made their first contribution in [#3765](https://github.com/sqlfluff/sqlfluff/pull/3765)

## [1.2.1] - 2022-07-15

## Highlights

This is primarily a bugfix release to resolve an issue with the 1.2.0 release
where the new version of `sqlfluff-templater-dbt` relied on functionality
from the new version of `sqlfluff` but the package configuration had not
been updated. Versions of the two packages are now pinned together.

## What’s Changed

* Pin sqlfluff-templater-dbt via release script [#3613](https://github.com/sqlfluff/sqlfluff/pull/3613) [@greg-finley](https://github.com/greg-finley)
* Specifying comma delimited is unnecessary [#3616](https://github.com/sqlfluff/sqlfluff/pull/3616) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Handle redshift temporary tables with # at the beginning of name [#3615](https://github.com/sqlfluff/sqlfluff/pull/3615) [@pdebelak](https://github.com/pdebelak)


## [1.2.0] - 2022-07-13

## Highlights
Major changes include:
* Adding AWS Athena as a dialect.
* A fix routine for L046 (whitespace in jinja tags), and the mechanisms for
  more source-only fixes in future.
* By default, large files (over 20k characters) are now skipped by sqlfluff. This
  limit is configurable and disable-able but exists as a sensible default to avoid
  the performance overhead of linting *very* large files.
* For the dbt templater, fatal compilation errors now no longer stop linting, and
  these files are now skipped instead. This enables projects to continue linting
  beyond the offending file and much better logging information to enable better
  debugging.

## What’s Changed

* Improve documentation for custom implemented rules [#3604](https://github.com/sqlfluff/sqlfluff/pull/3603) [@Aditya-Tripuraneni](https://github.com/Aditya-Tripuraneni)
* Add a skip and better logging for fatal dbt issues [#3603](https://github.com/sqlfluff/sqlfluff/pull/3603) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add large file check [#3600](https://github.com/sqlfluff/sqlfluff/pull/3600) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Oracle: extend support for `ALTER TABLE` [#3596](https://github.com/sqlfluff/sqlfluff/pull/3596) [@davidfuhr](https://github.com/davidfuhr)
* Immutability fixes [#3428](https://github.com/sqlfluff/sqlfluff/pull/3428) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Struct type should be a segment [#3591](https://github.com/sqlfluff/sqlfluff/pull/3591) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix Bracketed Struct issue [#3590](https://github.com/sqlfluff/sqlfluff/pull/3590) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Allow spaces and multiple signs for numeric literals [#3581](https://github.com/sqlfluff/sqlfluff/pull/3581) [@tunetheweb](https://github.com/tunetheweb)
* Add source fixing capability and fix routines for L046 [#3578](https://github.com/sqlfluff/sqlfluff/pull/3578) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Small grammar cleanup in team rollout docs [#3584](https://github.com/sqlfluff/sqlfluff/pull/3584) [@theianrobertson](https://github.com/theianrobertson)
* Postgres: `CREATE COLLATION` support [#3571](https://github.com/sqlfluff/sqlfluff/pull/3571) [@greg-finley](https://github.com/greg-finley)
* Redshift: Add `TOP X` to select clause modifiers [#3582](https://github.com/sqlfluff/sqlfluff/pull/3582) [@pdebelak](https://github.com/pdebelak)
* Postgres: Small fixes to `COMMENT ON` [#3566](https://github.com/sqlfluff/sqlfluff/pull/3566) [@greg-finley](https://github.com/greg-finley)
* Support MySQL system variables [#3576](https://github.com/sqlfluff/sqlfluff/pull/3576) [@qgallet](https://github.com/qgallet)
* Allow no alias for selects in CTEs with a column list [#3580](https://github.com/sqlfluff/sqlfluff/pull/3580) [@pdebelak](https://github.com/pdebelak)
* New dialect AWS Athena [#3551](https://github.com/sqlfluff/sqlfluff/pull/3551) [@cmotta](https://github.com/cmotta)
* Split apart `fix_string()`. [#3568](https://github.com/sqlfluff/sqlfluff/pull/3568) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fix incorrect L022 with postgres dialect with CTE argument list [#3570](https://github.com/sqlfluff/sqlfluff/pull/3570) [@pdebelak](https://github.com/pdebelak)
* Simplify lint fixing (prep for source fixes) [#3567](https://github.com/sqlfluff/sqlfluff/pull/3567) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Exclude .coverage.py from linting [#3564](https://github.com/sqlfluff/sqlfluff/pull/3564) [@zidder](https://github.com/zidder)
* L016: `ignore_comment_clauses` not working for postgres dialect [#3549](https://github.com/sqlfluff/sqlfluff/pull/3549) [@barrywhart](https://github.com/barrywhart)
* Groundwork for a fix routine for L046 [#3552](https://github.com/sqlfluff/sqlfluff/pull/3552) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add better handling for SQLFluffUserError when running core cli commands [#3431](https://github.com/sqlfluff/sqlfluff/pull/3431) [@alanmcruickshank](https://github.com/alanmcruickshank)

## New Contributors

* [@pdebelak](https://github.com/pdebelak) made their first contribution in [#3570](https://github.com/sqlfluff/sqlfluff/pull/3570)
* [@cmotta](https://github.com/cmotta) made their first contribution in [#3551](https://github.com/sqlfluff/sqlfluff/pull/3551)
* [@qgallet](https://github.com/qgallet) made their first contribution in [#3576](https://github.com/sqlfluff/sqlfluff/pull/3576)
* [@theianrobertson](https://github.com/theianrobertson) made their first contribution in [#3584](https://github.com/sqlfluff/sqlfluff/pull/3584)
* [@davidfuhr](https://github.com/davidfuhr) made their first contribution in [#3596](https://github.com/sqlfluff/sqlfluff/pull/3596)
* [@Aditya-Tripuraneni](https://github.com/Aditya-Tripuraneni) made their first contribution in [#3604](https://github.com/sqlfluff/sqlfluff/pull/3596)

## [1.1.0] - 2022-07-03

## Highlights
Major changes include:
* L066 - New rule to allow you to set min/max length requirements for aliases to ensure they are meaningful
* L062 - addition of `blocked_regex` as well as `blocked_words`
* L025 - fix several corner cases where aliases were removed inappropriately
* L059 is now disabled by default for Postgres
* Many more dialect improvements and bug fixes.

## Highlights

## What’s Changed

* L025: Derived query requires alias -- also handle UNION, etc. [#3548](https://github.com/sqlfluff/sqlfluff/pull/3548) [@barrywhart](https://github.com/barrywhart)
* L025 should not remove aliases from derived queries [#3546](https://github.com/sqlfluff/sqlfluff/pull/3546) [@barrywhart](https://github.com/barrywhart)
* T-SQL keyword functions should be treated as keywords [#3540](https://github.com/sqlfluff/sqlfluff/pull/3540) [@tunetheweb](https://github.com/tunetheweb)
* Fix issue where "--nocolor" is ignored [#3536)(https://github.com/sqlfluff/sqlfluff/pull/3536) [@barrywhart](https://github.com/barrywhart)
* Clickhouse: allow `FINAL` modifier [#3534](https://github.com/sqlfluff/sqlfluff/pull/3534) [@ThomAub](https://github.com/ThomAub)
* L018 change to just check for newlines rather than alignment [#3499](https://github.com/sqlfluff/sqlfluff/pull/3499) [@zidder](https://github.com/zidder)
* SparkSQL: Update terminator grammar for `HAVING`, `WHERE`, `GROUP BY` [#3526](https://github.com/sqlfluff/sqlfluff/pull/3526) [@R7L208](https://github.com/R7L208)
* Fix L025 false positive for T-SQL `VALUES` clause [#3533](https://github.com/sqlfluff/sqlfluff/pull/3533) [@barrywhart](https://github.com/barrywhart)
* New rule L066 for enforcing table alias lengths [#3384](https://github.com/sqlfluff/sqlfluff/pull/3384) [@f0rk](https://github.com/f0rk)
* Redshift: `CALL` statement [#3529](https://github.com/sqlfluff/sqlfluff/pull/3529) [@greg-finley](https://github.com/greg-finley)
* Core: Compile regexes at init time to avoid overhead [#3511](https://github.com/sqlfluff/sqlfluff/pull/3511) [@judahrand](https://github.com/judahrand)
* Disable L059 by default for Postgres [#3528](https://github.com/sqlfluff/sqlfluff/pull/3528) [@tunetheweb](https://github.com/tunetheweb)
* Core: Add `MultiStringParser` to match a collection of strings [#3510](https://github.com/sqlfluff/sqlfluff/pull/3510) [@judahrand](https://github.com/judahrand)
* SQLite: `PRIMARY KEY AUTOINCREMENT` [#3527](https://github.com/sqlfluff/sqlfluff/pull/3527) [@greg-finley](https://github.com/greg-finley)
* MySQL: Support `LOAD DATA` [#3518](https://github.com/sqlfluff/sqlfluff/pull/3518) [@greg-finley](https://github.com/greg-finley)
* Redshift: `GRANT EXECUTE ON PROCEDURES` [#3516](https://github.com/sqlfluff/sqlfluff/pull/3516) [@greg-finley](https://github.com/greg-finley)
* Allow `DEFAULT` expression in Redshift `ALTER TABLE ADD COLUMN` statements [#3513](https://github.com/sqlfluff/sqlfluff/pull/3513) [@menzenski](https://github.com/menzenski)
* BigQuery: Fix parsing of Array creation from full subquery [#3502](https://github.com/sqlfluff/sqlfluff/pull/3502) [@judahrand](https://github.com/judahrand)
* SparkSQL: Allow dateparts as table aliases [#3500](https://github.com/sqlfluff/sqlfluff/pull/3500) [@R7L208](https://github.com/R7L208)
* Fix `load_macros_from_path` to actually support multiple paths [#3488](https://github.com/sqlfluff/sqlfluff/pull/3488) [@emancu](https://github.com/emancu)
* Allow linter to apply fixes spanning more than 2 slices [#3492](https://github.com/sqlfluff/sqlfluff/pull/3492) [@barrywhart](https://github.com/barrywhart)
* Fix L022 false positive when the CTE definition has a column list [#3490](https://github.com/sqlfluff/sqlfluff/pull/3490) [@barrywhart](https://github.com/barrywhart)
* SparkSQL: Support for Delta `RESTORE` statement [#3486](https://github.com/sqlfluff/sqlfluff/pull/3486) [@R7L208](https://github.com/R7L208)
* Add values function to `SET` clause [#3483](https://github.com/sqlfluff/sqlfluff/pull/3483) [@hgranthorner](https://github.com/hgranthorner)
* SparkSQL: Support for `CONVERT TO DELTA` command [#3482](https://github.com/sqlfluff/sqlfluff/pull/3482) [@R7L208](https://github.com/R7L208)
* BigQuery: Remaining procedural statements [#3473](https://github.com/sqlfluff/sqlfluff/pull/3473) [@tunetheweb](https://github.com/tunetheweb)
* Postgres: support grouping sets [#3477](https://github.com/sqlfluff/sqlfluff/pull/3477) [@tunetheweb](https://github.com/tunetheweb)
* SparkSQL: Support for Delta syntax to create manifest files through the `GENERATE` command [#3478](https://github.com/sqlfluff/sqlfluff/pull/3478) [@R7L208](https://github.com/R7L208)
* Add config for optionally indenting contents of `ON` blocks [#3471](https://github.com/sqlfluff/sqlfluff/pull/3471) [@PeterBalsdon](https://github.com/PeterBalsdon)
* L026: check standalone aliases as well as table aliases [#3470](https://github.com/sqlfluff/sqlfluff/pull/3470) [@tunetheweb](https://github.com/tunetheweb)
* L045: Add handling for nested queries and CTEs [#3468](https://github.com/sqlfluff/sqlfluff/pull/3468) [@barrywhart](https://github.com/barrywhart)
* L062: add `blocked_regex` support [#3467](https://github.com/sqlfluff/sqlfluff/pull/3467) [@tunetheweb](https://github.com/tunetheweb)
* SparkSQL: Support for the Delta `DESCRIBE DETAIL` command [#3465](https://github.com/sqlfluff/sqlfluff/pull/3465) [@R7L208](https://github.com/R7L208)

## New Contributors

* [@PeterBalsdon](https://github.com/PeterBalsdon) made their first contribution in [#3471](https://github.com/sqlfluff/sqlfluff/pull/3471)
* [@hgranthorner](https://github.com/hgranthorner) made their first contribution in [#3483](https://github.com/sqlfluff/sqlfluff/pull/3483)
* [@emancu](https://github.com/emancu) made their first contribution in [#3488](https://github.com/sqlfluff/sqlfluff/pull/3488)
* [@judahrand](https://github.com/judahrand) made their first contribution in [#3502](https://github.com/sqlfluff/sqlfluff/pull/3502)
* [@f0rk](https://github.com/f0rk) made their first contribution in [#3384](https://github.com/sqlfluff/sqlfluff/pull/3384)
* [@zidder](https://github.com/zidder) made their first contribution in [#3499](https://github.com/sqlfluff/sqlfluff/pull/3499)
* [@ThomAub](https://github.com/ThomAub) made their first contribution in [#3534](https://github.com/sqlfluff/sqlfluff/pull/3534)

## [1.0.0] - 2022-06-17

## Highlights

This is the first _stable_ release of SQLFluff 🎉🎉🎉.

- _Does this mean there are no more bugs?_ **No.**
- _Does this mean we're going to stop developing new features?_ **No.**
- _Does this mean that this is a tool that is now broadly usable for many teams?_ **Yes.**

We've intentionally chosen to release 1.0.0 at a time of relative stability within SQLFluff and
not at a time when new big structural changes are being made. This means that there's a good
chance that this release is broadly usable. This also recognises that through the hard work
of a _huge_ number of contributors that we've built out this from a fringe tool, to something
which gets over 500k downloads a month and over 4k stars on Github.

There's still a lot to do, and some more exciting things on the horizon. If you want to be
part of this and join the team of contributors, come and hang out in our [slack community](https://join.slack.com/t/sqlfluff/shared_invite/zt-3qprhrisj-ClUo_1tLmYBzrVu5ZoDwIw)
or on our [twitter account](https://twitter.com/SQLFluff) where people can help you get
started. If you're a long time user, keep submitting bug reports and inputting
on [issues on Github](https://github.com/sqlfluff/sqlfluff/issues).

If you've never used SQLFluff before, or are hesitant about starting to use it in your day
to day work, now might be a good time to try it. We have guides on how to [get started with the tool](https://docs.sqlfluff.com/en/stable/gettingstarted.html),
and how to [get started with rolling out to a team](https://docs.sqlfluff.com/en/stable/teamrollout.html) in our docs.

## What’s Changed

* Swap to skip file if not found [#3464](https://github.com/sqlfluff/sqlfluff/pull/3464) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Postgres: treat `GENERATE_SERIES` as a value table function [#3463](https://github.com/sqlfluff/sqlfluff/pull/3463) [@tunetheweb](https://github.com/tunetheweb)
* Postgres: Support multiple `CONSTRAINTS` in `CREATE DOMAIN` [#3460](https://github.com/sqlfluff/sqlfluff/pull/3460) [@tunetheweb](https://github.com/tunetheweb)
* Redshift: Add `ANYELEMENT` support [#3458](https://github.com/sqlfluff/sqlfluff/pull/3458) [@tunetheweb](https://github.com/tunetheweb)
* Postgres: Optional select clause elements and better `ON CONFLICT` support [#3452](https://github.com/sqlfluff/sqlfluff/pull/3452) [@tunetheweb](https://github.com/tunetheweb)
* Add ClickHouse as a dialect [#3448](https://github.com/sqlfluff/sqlfluff/pull/3448) [@tunetheweb](https://github.com/tunetheweb)
* Postgres: allow keywords in qualified column references [#3450](https://github.com/sqlfluff/sqlfluff/pull/3450) [@tunetheweb](https://github.com/tunetheweb)
* Remove Baron Schwatz Dead Link [#3453](https://github.com/sqlfluff/sqlfluff/pull/3453) [@tunetheweb](https://github.com/tunetheweb)
* Postgres: Finish `ALTER TYPE` [#3451](https://github.com/sqlfluff/sqlfluff/pull/3451) [@greg-finley](https://github.com/greg-finley)
* SparkSQL: Add Delta Syntax for `DESCRIBE HISTORY` statement [#3447](https://github.com/sqlfluff/sqlfluff/pull/3447) [@R7L208](https://github.com/R7L208)
* Snowflake: Support Stage data file parameters in `FROM` clauses [#3446](https://github.com/sqlfluff/sqlfluff/pull/3446) [@tunetheweb](https://github.com/tunetheweb)
* Redshift: Support Object unpivoting [#3441](https://github.com/sqlfluff/sqlfluff/pull/3441) [@tunetheweb](https://github.com/tunetheweb)
* Python script to automate release [#3403](https://github.com/sqlfluff/sqlfluff/pull/3403) [@greg-finley](https://github.com/greg-finley)
* Remove Delta Lake Reference in README.md [#3444](https://github.com/sqlfluff/sqlfluff/pull/3444) [@R7L208](https://github.com/R7L208)
* Add `databricks` dialect as an alias for `sparksql` dialect [#3440](https://github.com/sqlfluff/sqlfluff/pull/3440) [@R7L208](https://github.com/R7L208)
* Make all Postgres identifiers quotable  [#3442](https://github.com/sqlfluff/sqlfluff/pull/3442) [@tunetheweb](https://github.com/tunetheweb)
* Update JinjaAnalyzer and JinjaTracer to handle `{% block %}` [#3436](https://github.com/sqlfluff/sqlfluff/pull/3436) [@barrywhart](https://github.com/barrywhart)
* SparkSQL: Add support for Delta `VACUUM` statement [#3439](https://github.com/sqlfluff/sqlfluff/pull/3439) [@R7L208](https://github.com/R7L208)
* Warning for parsing errors extended to all dialects [#3411](https://github.com/sqlfluff/sqlfluff/pull/3411) [@mdahlman](https://github.com/mdahlman)
* Handle templater validation errors more gracefully [#3433](https://github.com/sqlfluff/sqlfluff/pull/3433) [@alanmcruickshank](https://github.com/alanmcruickshank)
* MYSQL: allow for escaped single quotes [#3424](https://github.com/sqlfluff/sqlfluff/pull/3424) [@mdahlman](https://github.com/mdahlman)
* L027: Fix false positives by reverting the PR for issue #2992: Check table aliases exist [#3435](https://github.com/sqlfluff/sqlfluff/pull/3435) [@barrywhart](https://github.com/barrywhart)
* Allow `numeric_dollar` templater to have curly braces, update `dollar` + `numeric_dollar` templater examples in docs [#3432](https://github.com/sqlfluff/sqlfluff/pull/3432) [@menzenski](https://github.com/menzenski)
* Allow Redshift `IDENTITY` column `(seed, step)` to be optional [#3430](https://github.com/sqlfluff/sqlfluff/pull/3430) [@menzenski](https://github.com/menzenski)
* L036: Make wildcard behavior configurable [#3426](https://github.com/sqlfluff/sqlfluff/pull/3426) [@barrywhart](https://github.com/barrywhart)
* L034: Don't autofix if numeric column references [#3423](https://github.com/sqlfluff/sqlfluff/pull/3423) [@barrywhart](https://github.com/barrywhart)
* L036: Treat wildcard as multiple select targets (i.e. separate line) [#3422](https://github.com/sqlfluff/sqlfluff/pull/3422) [@barrywhart](https://github.com/barrywhart)
* Snowflake: IDENTIFIER pseudo-function [#3409](https://github.com/sqlfluff/sqlfluff/pull/3409) [@mdahlman](https://github.com/mdahlman)
* SNOWFLAKE: Fully referenced object names in clone statements [#3414](https://github.com/sqlfluff/sqlfluff/pull/3414) [@mdahlman](https://github.com/mdahlman)
* Unpin coverage now issue with 6.3 has been resolved [#3393](https://github.com/sqlfluff/sqlfluff/pull/3393) [@tunetheweb](https://github.com/tunetheweb)
* L045: handle `UPDATE` statements with CTEs [#3397](https://github.com/sqlfluff/sqlfluff/pull/3397) [@tunetheweb](https://github.com/tunetheweb)
* L027: Add support for `ignore_words` [#3398](https://github.com/sqlfluff/sqlfluff/pull/3398) [@dmohns](https://github.com/dmohns)
* Postgres: Allow `CREATE FUNCTION` to use Expressions in default values [#3408](https://github.com/sqlfluff/sqlfluff/pull/3408) [@tunetheweb](https://github.com/tunetheweb)
* Fix bug in `apply_fixes()` with leading/trailing whitespace [#3407](https://github.com/sqlfluff/sqlfluff/pull/3407) [@barrywhart](https://github.com/barrywhart)
* Redshift: Correct `ALTER TABLE` syntax [#3395](https://github.com/sqlfluff/sqlfluff/pull/3395) [@tunetheweb](https://github.com/tunetheweb)
* Postgres: Parse index with column sort [#3405](https://github.com/sqlfluff/sqlfluff/pull/3405) [@greg-finley](https://github.com/greg-finley)
* MySQL: Improve SET Syntax for Variable Assignment [#3394](https://github.com/sqlfluff/sqlfluff/pull/3394) [@mdahlman](https://github.com/mdahlman)
* Handle Postgres-style type casts when using the `colon_nospaces` templating style [#3383](https://github.com/sqlfluff/sqlfluff/pull/3383) [@benji-york](https://github.com/benji-york)
* Capitalization in help message [#3385](https://github.com/sqlfluff/sqlfluff/pull/3385) [@mdahlman](https://github.com/mdahlman)
* MySQL: Update keywords [#3381](https://github.com/sqlfluff/sqlfluff/pull/3381) [@mdahlman](https://github.com/mdahlman)
* Teradata: Database statement and Set Session Database [#3382](https://github.com/sqlfluff/sqlfluff/pull/3382) [@mdahlman](https://github.com/mdahlman)


## New Contributors
* [@benji-york](https://github.com/benji-york) made their first contribution in [#3383](https://github.com/sqlfluff/sqlfluff/pull/3383)
* [@menzenski](https://github.com/menzenski) made their first contribution in [#3430](https://github.com/sqlfluff/sqlfluff/pull/3430)

## [0.13.2] - 2022-05-20

## Highlights
Major changes include:
* Fix bug causing L003 to report indentation errors for templated code - sorry we know that one's caused many of you some grief :-(
* Initial support of SOQL (Salesforce Object Query Language).
* Additional Placeholder templating options.
* Start of BigQuery procedural language support (starting simple `FOR` statements and `CREATE PROCEDURE` statements).
* New rule L065 to put set operators onto new lines.
* Many more dialect improvements and bug fixes.

## What’s Changed

* All dialects: Allow `RESPECT NULLS`/`IGNORE NULLS` in window functions [#3376](https://github.com/sqlfluff/sqlfluff/pull/3376) [@tunetheweb](https://github.com/tunetheweb)
* Postgres: correct `RETURNS TABLE` column type [#3379](https://github.com/sqlfluff/sqlfluff/pull/3379) [@tunetheweb](https://github.com/tunetheweb)
* L065: Add rule for set operators surrounded by newlines [#3330](https://github.com/sqlfluff/sqlfluff/pull/3330) [@dmohns](https://github.com/dmohns)
* L064: Apply preferred quote-style for partially templated quoted literals [#3300](https://github.com/sqlfluff/sqlfluff/pull/3300) [@dmohns](https://github.com/dmohns)
* BigQuery: Support Stored Procedures [#3369](https://github.com/sqlfluff/sqlfluff/pull/3369) [@tunetheweb](https://github.com/tunetheweb)
* MySQL extra Boolean operators (`&&`, `||`, `!`) [#3359](https://github.com/sqlfluff/sqlfluff/pull/3359) [@mdahlman](https://github.com/mdahlman)
* Postgres and Redshift: Support `LOCK [TABLE]` [#3350](https://github.com/sqlfluff/sqlfluff/pull/3350) [@tunetheweb](https://github.com/tunetheweb)
* Placeholder updates: Allow optional braces in dollar placeholders, add `colon_nospaces`, and cast to string [#3354](https://github.com/sqlfluff/sqlfluff/pull/3354) [@tunetheweb](https://github.com/tunetheweb)
* BigQuery: Basic `FOR..IN..DO...END FOR` support [#3340](https://github.com/sqlfluff/sqlfluff/pull/3340) [@tunetheweb](https://github.com/tunetheweb)
* L025: exclude `VALUES` clauses [#3358](https://github.com/sqlfluff/sqlfluff/pull/3358) [@tunetheweb](https://github.com/tunetheweb)
* GitHub Actions: Update existing PR on new runs [#3367](https://github.com/sqlfluff/sqlfluff/pull/3367) [@greg-finley](https://github.com/greg-finley)
* GitHub Actions: Copy draft release notes to CHANGELOG [#3360](https://github.com/sqlfluff/sqlfluff/pull/3360) [@greg-finley](https://github.com/greg-finley)
* GitHub Action to set version number [#3347](https://github.com/sqlfluff/sqlfluff/pull/3347) [@greg-finley](https://github.com/greg-finley)
* Postgres and Redshift: support `ALTER SCHEMA` [#3346](https://github.com/sqlfluff/sqlfluff/pull/3346) [@mdahlman](https://github.com/mdahlman)
* MySQL: better `SELECT..INTO` support [#3351](https://github.com/sqlfluff/sqlfluff/pull/3351) [@tunetheweb](https://github.com/tunetheweb)
* Postgres: support better function calls in `CREATE TRIGGER` [#3349](https://github.com/sqlfluff/sqlfluff/pull/3349) [@tunetheweb](https://github.com/tunetheweb)
* Misc rule doc updates [#3352](https://github.com/sqlfluff/sqlfluff/pull/3352) [@tunetheweb](https://github.com/tunetheweb)
* Snowflake: Move `CASE` keyword to Unreserved list [#3353](https://github.com/sqlfluff/sqlfluff/pull/3353) [@tunetheweb](https://github.com/tunetheweb)
* MySQL: Added support for multiple variables in `SET` statement. [#3328](https://github.com/sqlfluff/sqlfluff/pull/3328) [@cgkoutzigiannis](https://github.com/cgkoutzigiannis)
* SOQL: Support `date_n_literal` [#3344](https://github.com/sqlfluff/sqlfluff/pull/3344) [@greg-finley](https://github.com/greg-finley)
* Update Docs: Getting Started and Index [#3339](https://github.com/sqlfluff/sqlfluff/pull/3339) [@mdahlman](https://github.com/mdahlman)
* SOQL: Disable L026 rule [#3338](https://github.com/sqlfluff/sqlfluff/pull/3338) [@greg-finley](https://github.com/greg-finley)
* Fix critical parse error logged after L003 fix [#3337](https://github.com/sqlfluff/sqlfluff/pull/3337) [@barrywhart](https://github.com/barrywhart)
* SOQL: Disallow non-`SELECT` statements [#3329](https://github.com/sqlfluff/sqlfluff/pull/3329) [@greg-finley](https://github.com/greg-finley)
* ci: bump github actions [#3336](https://github.com/sqlfluff/sqlfluff/pull/3336) [@Fdawgs](https://github.com/Fdawgs)
* Start SOQL dialect [#3312](https://github.com/sqlfluff/sqlfluff/pull/3312) [@greg-finley](https://github.com/greg-finley)
* Hive: support `CLUSTER`, `DISTRIBUTE`, `SORT BY` [#3304](https://github.com/sqlfluff/sqlfluff/pull/3304) [@barunpuri](https://github.com/barunpuri)
* Fix typo in Configuration documentation [#3319](https://github.com/sqlfluff/sqlfluff/pull/3319) [@mdahlman](https://github.com/mdahlman)
* L011: Support `MERGE` statements [#3292](https://github.com/sqlfluff/sqlfluff/pull/3292) [@tunetheweb](https://github.com/tunetheweb)
* BigQuery: Add workaround to fix false-positves of L063 [#3306](https://github.com/sqlfluff/sqlfluff/pull/3306) [@dmohns](https://github.com/dmohns)
* Snowflake: `REMOVE` statement rework [#3308](https://github.com/sqlfluff/sqlfluff/pull/3308) [@jmc-bbk](https://github.com/jmc-bbk)
* Snowflake: `PUT` statement [#3307](https://github.com/sqlfluff/sqlfluff/pull/3307) [@jmc-bbk](https://github.com/jmc-bbk)
* Snowflake: `GET` statement [#3305](https://github.com/sqlfluff/sqlfluff/pull/3305) [@jmc-bbk](https://github.com/jmc-bbk)
* Snowflake: Support `ALTER EXTERNAL TABLE` [#3302](https://github.com/sqlfluff/sqlfluff/pull/3302) [@jmc-bbk](https://github.com/jmc-bbk)
* T-SQL: Fix `PIVOT` placement [#3298](https://github.com/sqlfluff/sqlfluff/pull/3298) [@jpers36](https://github.com/jpers36)
* Cleanup role references [#3287](https://github.com/sqlfluff/sqlfluff/pull/3287) [@tunetheweb](https://github.com/tunetheweb)
* Adding Typeform and videoask into inthewild.rst [#3296](https://github.com/sqlfluff/sqlfluff/pull/3296) [@omonereo-tf](https://github.com/omonereo-tf)
* Snowflake: `LIST` statement enhancement [#3295](https://github.com/sqlfluff/sqlfluff/pull/3295) [@jmc-bbk](https://github.com/jmc-bbk)
* MySQL: Support `CREATE USER` [#3289](https://github.com/sqlfluff/sqlfluff/pull/3289) [@greg-finley](https://github.com/greg-finley)
* Snowflake: CREATE STAGE grammar enhancement for file formats [#3293](https://github.com/sqlfluff/sqlfluff/pull/3293) [@jmc-bbk](https://github.com/jmc-bbk)
* T-SQL: Complete support for `DELETE` statement [#3285](https://github.com/sqlfluff/sqlfluff/pull/3285) [@pguyot](https://github.com/pguyot)
* MySQL: Support account names [#3286](https://github.com/sqlfluff/sqlfluff/pull/3286) [@greg-finley](https://github.com/greg-finley)
* L028: In T-SQL dialect, table variables cannot be used to qualify references [#3283](https://github.com/sqlfluff/sqlfluff/pull/3283) [@barrywhart](https://github.com/barrywhart)
* L007: An operator on a line by itself is okay [#3281](https://github.com/sqlfluff/sqlfluff/pull/3281) [@barrywhart](https://github.com/barrywhart)
* L046 (spaces around Jinja tags) should check all slices in a segment [#3279](https://github.com/sqlfluff/sqlfluff/pull/3279) [@barrywhart](https://github.com/barrywhart)
* L003 bug fix: Not ignoring templated newline [#3278](https://github.com/sqlfluff/sqlfluff/pull/3278) [@barrywhart](https://github.com/barrywhart)

## New Contributors

* [@omonereo-tf](https://github.com/omonereo-tf) made their first contribution in [#3296](https://github.com/sqlfluff/sqlfluff/pull/3296)
* [@mdahlman](https://github.com/mdahlman) made their first contribution in [#3319](https://github.com/sqlfluff/sqlfluff/pull/3319)
* [@cgkoutzigiannis](https://github.com/cgkoutzigiannis) made their first contribution in [#3328](https://github.com/sqlfluff/sqlfluff/pull/3328)


## [0.13.1] - 2022-05-06

## Highlights
Major changes include:
* Addition of "rule groups" (currently `core` and `all`) to allow ease of turning on and off groups of rules.
* Addition of `db2` dialect
* PRS errors are now highlighted in red.
* Many bugs fixes and dialect improvements

## What’s Changed
* Allow optional `AS` in `MERGE` statements using `SELECT` [#3276](https://github.com/sqlfluff/sqlfluff/pull/3276) [@tunetheweb](https://github.com/tunetheweb)
* Add groups each rule is in to Rules documentation [#3272](https://github.com/sqlfluff/sqlfluff/pull/3272) [@tunetheweb](https://github.com/tunetheweb)
* BigQuery: Enhanced `EXPORT DATA` statement [#3267](https://github.com/sqlfluff/sqlfluff/pull/3267) [@tunetheweb](https://github.com/tunetheweb)
* BigQuery: `CREATE TABLE` support for `COPY` and `LIKE` [#3266](https://github.com/sqlfluff/sqlfluff/pull/3266) [@tunetheweb](https://github.com/tunetheweb)
* Improve error on missing keywords [#3268](https://github.com/sqlfluff/sqlfluff/pull/3268) [@greg-finley](https://github.com/greg-finley)
* MySQL: Add `FLUSH` support [#3269](https://github.com/sqlfluff/sqlfluff/pull/3269) [@greg-finley](https://github.com/greg-finley)
* Postgres: Add `ALTER TYPE` support [#3265](https://github.com/sqlfluff/sqlfluff/pull/3265) [@greg-finley](https://github.com/greg-finley)
* Bug fix: L036 handle single-column `SELECT` with comment on same line as `SELECT` keyword [#3259](https://github.com/sqlfluff/sqlfluff/pull/3259) [@barrywhart](https://github.com/barrywhart)
* Put working example in the README [#3261](https://github.com/sqlfluff/sqlfluff/pull/3261) [@greg-finley](https://github.com/greg-finley)
* Snowflake: Add `CREATE FILE FORMAT` Support [#3104](https://github.com/sqlfluff/sqlfluff/pull/3104) [@jmc-bbk](https://github.com/jmc-bbk)
* Bug fix: Disable L059 in snowflake dialect [#3260](https://github.com/sqlfluff/sqlfluff/pull/3260) [@barrywhart](https://github.com/barrywhart)
* Remove redundant `Anything()` from `match_grammars` [#3258](https://github.com/sqlfluff/sqlfluff/pull/3258) [@tunetheweb](https://github.com/tunetheweb)
* Postgres: Add `DOMAIN` support [#3257](https://github.com/sqlfluff/sqlfluff/pull/3257) [@tunetheweb](https://github.com/tunetheweb)
* T-SQL: Allow optional brackets with `EXECUTE` [#3255](https://github.com/sqlfluff/sqlfluff/pull/3255) [@pguyot](https://github.com/pguyot)
* Add rule groups and a core rules group [#3142](https://github.com/sqlfluff/sqlfluff/pull/3142) [@pwildenhain](https://github.com/pwildenhain)
* MySQL: Better `UNSIGNED` support [#3250](https://github.com/sqlfluff/sqlfluff/pull/3250) [@tunetheweb](https://github.com/tunetheweb)
* MySQL (and others): Support `DROP TEMPORARY TABLE` [#3251](https://github.com/sqlfluff/sqlfluff/pull/3251) [@tunetheweb](https://github.com/tunetheweb)
* Add Db2 dialect [#3231](https://github.com/sqlfluff/sqlfluff/pull/3231) [@ddresslerlegalplans](https://github.com/ddresslerlegalplans)
* BigQuery: Add `CREATE EXTERNAL TABLE` statement [#3241](https://github.com/sqlfluff/sqlfluff/pull/3241) [@dmohns](https://github.com/dmohns)
* SQLite: Add support for expressions in `CREATE INDEX` columns [#3240](https://github.com/sqlfluff/sqlfluff/pull/3240) [@tunetheweb](https://github.com/tunetheweb)
* Fix exception in `check_still_complete` and matching in `StartsWith` [#3236](https://github.com/sqlfluff/sqlfluff/pull/3236) [@tunetheweb](https://github.com/tunetheweb)
* Snowflake: Add Support for `DROP` Statements [#3238](https://github.com/sqlfluff/sqlfluff/pull/3238) [@chrisalexeev](https://github.com/chrisalexeev)
* Allow YAML generation script to accept arguments when run through `tox` [#3233](https://github.com/sqlfluff/sqlfluff/pull/3233) [@tunetheweb](https://github.com/tunetheweb)
* Bug fix: Cleanly catch and report errors during `load_macros_from_path` [#3239](https://github.com/sqlfluff/sqlfluff/pull/3239) [@barrywhart](https://github.com/barrywhart)
* Indent procedure parameters [#3234](https://github.com/sqlfluff/sqlfluff/pull/3234) [@fdw](https://github.com/fdw)
* Enhance `apply_fixes()` to automatically fix violations of `can_start_end_non_code` [#3232](https://github.com/sqlfluff/sqlfluff/pull/3232) [@barrywhart](https://github.com/barrywhart)
* T-SQL: Fix `for xml path` identifier [#3230](https://github.com/sqlfluff/sqlfluff/pull/3230) [@fdw](https://github.com/fdw)
* SparkSQL: Additional Delta Merge Test Cases [#3228](https://github.com/sqlfluff/sqlfluff/pull/3228) [@R7L208](https://github.com/R7L208)
* Fix bug where L018 warns inappropriately if CTE definition includes a column list [#3227](https://github.com/sqlfluff/sqlfluff/pull/3227) [@barrywhart](https://github.com/barrywhart)
* BigQuery: Better `STRUCT` support [#3217](https://github.com/sqlfluff/sqlfluff/pull/3217) [@tunetheweb](https://github.com/tunetheweb)
* Fix bug where L003 and L036 fixes caused a parse error [#3221](https://github.com/sqlfluff/sqlfluff/pull/3221) [@barrywhart](https://github.com/barrywhart)
* Make `IF EXISTS` work with `UNION` selects [#3218](https://github.com/sqlfluff/sqlfluff/pull/3218) [@fdw](https://github.com/fdw)
* Fix bug where the `fix_even_unparsable` setting was not being respected in `.sqlfluff` [#3220](https://github.com/sqlfluff/sqlfluff/pull/3220) [@barrywhart](https://github.com/barrywhart)
* BigQuery: Better `DELETE` table support [#3224](https://github.com/sqlfluff/sqlfluff/pull/3224) [@tunetheweb](https://github.com/tunetheweb)
* Snowflake: `ALTER MATERIALIZED VIEW` statement [#3215](https://github.com/sqlfluff/sqlfluff/pull/3215) [@jmc-bbk](https://github.com/jmc-bbk)
* BigQuery: recognise `DATE`, `DATETIME` and `TIME` as a date parts for `EXTRACT` [#3209](https://github.com/sqlfluff/sqlfluff/pull/3209) [@tunetheweb](https://github.com/tunetheweb)
* Postgres: enhanced `UPDATE` statement support [#3203](https://github.com/sqlfluff/sqlfluff/pull/3203) [@tunetheweb](https://github.com/tunetheweb)
* Prevent Date Constructors from being changed to double quotes by L064 [#3212](https://github.com/sqlfluff/sqlfluff/pull/3212) [@tunetheweb](https://github.com/tunetheweb)
* Postgres: Fix `DROP EXTENSION` syntax [#3213](https://github.com/sqlfluff/sqlfluff/pull/3213) [@tunetheweb](https://github.com/tunetheweb)
* Snowflake: Handle `FLATTEN()` table function aliases correctly in L025, L027, L028 [#3194](https://github.com/sqlfluff/sqlfluff/pull/3194) [@barrywhart](https://github.com/barrywhart)
* Snowflake: Function `LANGUAGE SQL` [#3202](https://github.com/sqlfluff/sqlfluff/pull/3202) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: Enhanced `CREATE MATERIALIZED VIEW` [#3204](https://github.com/sqlfluff/sqlfluff/pull/3204) [@tunetheweb](https://github.com/tunetheweb)
* T-SQL: Support basic `FOR XML` statements [#3193](https://github.com/sqlfluff/sqlfluff/pull/3193) [@fdw](https://github.com/fdw)
* T-SQL: Fix cursor syntax [#3192](https://github.com/sqlfluff/sqlfluff/pull/3192) [@fdw](https://github.com/fdw)
* Snowflake: `REMOVE` statement enhancement [#3191](https://github.com/sqlfluff/sqlfluff/pull/3191) [@jmc-bbk](https://github.com/jmc-bbk)
* Snowflake: Moved `VIEW` to unreserved keywords [#3190](https://github.com/sqlfluff/sqlfluff/pull/3190) [@WittierDinosaur](https://github.com/WittierDinosaur)
* BigQuery: Support `EXPORT DATA` [#3177](https://github.com/sqlfluff/sqlfluff/pull/3177) [@tunetheweb](https://github.com/tunetheweb)
* T-SQL: Fix exception when using variable names in `FROM` clause [#3175](https://github.com/sqlfluff/sqlfluff/pull/3175) [@tunetheweb](https://github.com/tunetheweb)
* Fix bug where `encoding` setting in .sqlfluff file was not being respected [#3170](https://github.com/sqlfluff/sqlfluff/pull/3170) [@barrywhart](https://github.com/barrywhart)
* Highlight `PRS` errors in red [#3168](https://github.com/sqlfluff/sqlfluff/pull/3168) [@OTooleMichael](https://github.com/OTooleMichael)
* Remove unnecessary `StartsWith` and make `terminator` mandatory when using it [#3165](https://github.com/sqlfluff/sqlfluff/pull/3165) [@tunetheweb](https://github.com/tunetheweb)
* Postgres: Support Composite Types [#3167](https://github.com/sqlfluff/sqlfluff/pull/3167) [@tunetheweb](https://github.com/tunetheweb)
* T-SQL: Support opening, closing, deallocating and fetching cursors [#3166](https://github.com/sqlfluff/sqlfluff/pull/3166) [@fdw](https://github.com/fdw)
* T-SQL: Add declaration of cursors [#3164](https://github.com/sqlfluff/sqlfluff/pull/3164) [@fdw](https://github.com/fdw)
* Missed #3151 from CHANGELOG [#3163](https://github.com/sqlfluff/sqlfluff/pull/3163) [@tunetheweb](https://github.com/tunetheweb)
* Bug fix: L028 sometimes makes incorrect fix when there are subqueries [#3156](https://github.com/sqlfluff/sqlfluff/pull/3156) [@barrywhart](https://github.com/barrywhart)
* T-SQL: Support `OUTPUT INTO` [#3162](https://github.com/sqlfluff/sqlfluff/pull/3162) [@fdw](https://github.com/fdw)
* T-SQL: Add `CREATE TYPE` statement [#3154](https://github.com/sqlfluff/sqlfluff/pull/3154) [@fdw](https://github.com/fdw)
* Hive: Support`TABLESAMPLE` [#3159](https://github.com/sqlfluff/sqlfluff/pull/3159) [@barunpuri](https://github.com/barunpuri)
* Hive: Support back quoted identifier and literal [#3158](https://github.com/sqlfluff/sqlfluff/pull/3158) [@barunpuri](https://github.com/barunpuri)
* T-SQL: Add table hints to `INSERT` and `DELETE` [#3155](https://github.com/sqlfluff/sqlfluff/pull/3155) [@fdw](https://github.com/fdw)


## New Contributors
* [@ddresslerlegalplans](https://github.com/ddresslerlegalplans) made their first contribution in [#3231](https://github.com/sqlfluff/sqlfluff/pull/3231)
* [@greg-finley](https://github.com/greg-finley) made their first contribution in [#3261](https://github.com/sqlfluff/sqlfluff/pull/3261)


## [0.13.0] - 2022-04-22

## Highlights
Major changes include:
* New Rule (L064) for preferred quotes for quoted literals
* Rule speed improvements and fixing performance regression from 0.12.0
* Add configuration option to disallow hanging indents in L003
* Add `ignore_words_regex` configuration option for rules
* New GitHub Annotations option
* Many bug fixes and dialect improvements

## What’s Changed
* Redshift: Fix CREATE TABLE column constraints and COPY [#3151](https://github.com/sqlfluff/sqlfluff/pull/3151) [@tunetheweb](https://github.com/tunetheweb)
* New Rule L064: Consistent usage of preferred quotes for quoted literals [#3118](https://github.com/sqlfluff/sqlfluff/pull/3118) [@dmohns](https://github.com/dmohns)
* L025 bug fix: stop incorrectly flagging on nested inner joins [#3145](https://github.com/sqlfluff/sqlfluff/pull/3145) [@tunetheweb](https://github.com/tunetheweb)
* T-SQL: Add labels, as well as `GRANT`/`DENY`/`REVOKE` [#3149](https://github.com/sqlfluff/sqlfluff/pull/3149) [@tunetheweb](https://github.com/tunetheweb)
* Snowflake: allow bracketless `VALUES` in `FROM` clauses [#3141](https://github.com/sqlfluff/sqlfluff/pull/3141) [@tunetheweb](https://github.com/tunetheweb)
* T-SQL: Support `TRY_CONVERT` [#3143](https://github.com/sqlfluff/sqlfluff/pull/3143) [@fdw](https://github.com/fdw)
* T-SQL: Support `NVARCHAR(MAX)` [#3130](https://github.com/sqlfluff/sqlfluff/pull/3130) [@fdw](https://github.com/fdw)
* Allow column-less `INSERT INTO` with bracketed `SELECT` in ANSI and BigQuery [#3139](https://github.com/sqlfluff/sqlfluff/pull/3139) [@tunetheweb](https://github.com/tunetheweb)
* Hive: Support dynamic partition insert [#3126](https://github.com/sqlfluff/sqlfluff/pull/3126) [@barunpuri](https://github.com/barunpuri)
* T-SQL - `ALTER TABLE` - add support for `WITH CHECK ADD CONSTRAINT` and `CHECK CONSTRAINT` [#3132](https://github.com/sqlfluff/sqlfluff/pull/3132) [@nevado](https://github.com/nevado)
* TSQL: Support names for transactions [#3129](https://github.com/sqlfluff/sqlfluff/pull/3129) [@fdw](https://github.com/fdw)
* Snowflake: `StartsWith()` in `FromExpressionElementSegment` caused performance issues for large queries [#3128](https://github.com/sqlfluff/sqlfluff/pull/3128) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Fix parsing of Compound Statements [#3121](https://github.com/sqlfluff/sqlfluff/pull/3121) [@jonyscathe](https://github.com/jonyscathe)
* SparkSQL: Update to support all valid Literal Types [#3102](https://github.com/sqlfluff/sqlfluff/pull/3102) [@R7L208](https://github.com/R7L208)
* TSQL: Exclude non-function-name keywords from function names [#3112](https://github.com/sqlfluff/sqlfluff/pull/3112) [@jpers36](https://github.com/jpers36)
* ANSI `AT TIME ZONE` parsing improvements [#3115](https://github.com/sqlfluff/sqlfluff/pull/3115) [@tunetheweb](https://github.com/tunetheweb)
* When fixing a file, preserve the input file's permissions [#3114](https://github.com/sqlfluff/sqlfluff/pull/3114) [@barrywhart](https://github.com/barrywhart)
* Bug: L058 (flatten nested `CASE`) triggers incorrectly (the `ELSE` contains additional code) [#3113](https://github.com/sqlfluff/sqlfluff/pull/3113) [@barrywhart](https://github.com/barrywhart)
* Bug fix: Handle "lint" human-format file output correctly [#3109](https://github.com/sqlfluff/sqlfluff/pull/3109) [@barrywhart](https://github.com/barrywhart)
* L003: Add configuration option to disallow hanging indents [#3063](https://github.com/sqlfluff/sqlfluff/pull/3063) [@dmohns](https://github.com/dmohns)
* Add native Github-actions output [#3107](https://github.com/sqlfluff/sqlfluff/pull/3107) [@dmohns](https://github.com/dmohns)
* Improved signed literal parsing [#3108](https://github.com/sqlfluff/sqlfluff/pull/3108) [@tunetheweb](https://github.com/tunetheweb)
* Don't allow fixes to span template blocks [#3105](https://github.com/sqlfluff/sqlfluff/pull/3105) [@barrywhart](https://github.com/barrywhart)
* Add `ignore_words_regex` configuration option [#3098](https://github.com/sqlfluff/sqlfluff/pull/3098) [@dmohns](https://github.com/dmohns)
* Redshift: Better `AT TIME ZONE` support [#3087](https://github.com/sqlfluff/sqlfluff/pull/3087) [@tunetheweb](https://github.com/tunetheweb)
* Fix In The Wild typo [#3100](https://github.com/sqlfluff/sqlfluff/pull/3100) [@sivaraam](https://github.com/sivaraam)
* Snowflake: Add Create Storage Integration grammar. [#3075](https://github.com/sqlfluff/sqlfluff/pull/3075) [@jmc-bbk](https://github.com/jmc-bbk)
* ANSI: Allow `indented_using_on` in `MERGE` statements `ON` [#3096](https://github.com/sqlfluff/sqlfluff/pull/3096) [@dmohns](https://github.com/dmohns)
* Postgres: Support `COLLATE` in more clauses [#3095](https://github.com/sqlfluff/sqlfluff/pull/3095) [@tunetheweb](https://github.com/tunetheweb)
* BigQuery: Support `NORMALIZE` function [#3086](https://github.com/sqlfluff/sqlfluff/pull/3086) [@tunetheweb](https://github.com/tunetheweb)
* ANSI (and other dialects): Add `DROP FUNCTION` support [#3082](https://github.com/sqlfluff/sqlfluff/pull/3082) [@tunetheweb](https://github.com/tunetheweb)
* Postgres: Support `DROP EXTENSION` [#3083](https://github.com/sqlfluff/sqlfluff/pull/3083) [@tunetheweb](https://github.com/tunetheweb)
* Snowflake: Fix bug in Describe Statement [#3076](https://github.com/sqlfluff/sqlfluff/pull/3076) [@jmc-bbk](https://github.com/jmc-bbk)
* Update individual rules to take advantage of core rule processing changes [#3041](https://github.com/sqlfluff/sqlfluff/pull/3041) [@barrywhart](https://github.com/barrywhart)
* L003 forgives non misbalanced Jinja tags [#3065](https://github.com/sqlfluff/sqlfluff/pull/3065) [@OTooleMichael](https://github.com/OTooleMichael)
* Fix tsql dialect `EXEC = @Variable StoredProc` Failed Parsing Bug (#3070) [#3077](https://github.com/sqlfluff/sqlfluff/pull/3077) [@MartynJones87](https://github.com/MartynJones87)
* Snowflake Dialect: Add External Function DDL [#3071](https://github.com/sqlfluff/sqlfluff/pull/3071) [@chrisalexeev](https://github.com/chrisalexeev)
* SparkSQL: Support for Delta `UPDATE` statement syntax [#3073](https://github.com/sqlfluff/sqlfluff/pull/3073) [@R7L208](https://github.com/R7L208)
* SparkSQL: Test cases for Delta `DELETE FROM` syntax [#3072](https://github.com/sqlfluff/sqlfluff/pull/3072) [@R7L208](https://github.com/R7L208)
* Postgres: Support quoted `LANGUAGE` params [#3068](https://github.com/sqlfluff/sqlfluff/pull/3068) [@tunetheweb](https://github.com/tunetheweb)
* Fix bug handling Jinja set with multiple vars, e.g.: `{% set a, b = 1, 2 %}` [#3066](https://github.com/sqlfluff/sqlfluff/pull/3066) [@barrywhart](https://github.com/barrywhart)
* L007 should ignore templated newlines [#3067](https://github.com/sqlfluff/sqlfluff/pull/3067) [@barrywhart](https://github.com/barrywhart)
* Allow aliases to pass L028 [#3062](https://github.com/sqlfluff/sqlfluff/pull/3062) [@tunetheweb](https://github.com/tunetheweb)
* Refactor core rule processing for flexibility and speed [#3061](https://github.com/sqlfluff/sqlfluff/pull/3061) [@barrywhart](https://github.com/barrywhart)
* Add editorconfig and precommit for SQL and YML files [#3058](https://github.com/sqlfluff/sqlfluff/pull/3058) [@tunetheweb](https://github.com/tunetheweb)
* Rule L003 performance: Cache the line number and last newline position [#3060](https://github.com/sqlfluff/sqlfluff/pull/3060) [@barrywhart](https://github.com/barrywhart)
* Fixed documentation for `sql_file_exts` example [#3059](https://github.com/sqlfluff/sqlfluff/pull/3059) [@KulykDmytro](https://github.com/KulykDmytro)
* BigQuery: Support `SAFE` functions [#3048](https://github.com/sqlfluff/sqlfluff/pull/3048) [@tunetheweb](https://github.com/tunetheweb)
* Postgres: Fix `UNNEST` for L025 [#3054](https://github.com/sqlfluff/sqlfluff/pull/3054) [@tunetheweb](https://github.com/tunetheweb)
* Exasol: `CREATE/DROP/ALTER USER/ROLE` clean up for consistency [#3045](https://github.com/sqlfluff/sqlfluff/pull/3045) [@tunetheweb](https://github.com/tunetheweb)
* Postgres add `ALTER ROLE`/`ALTER USER` support [#3043](https://github.com/sqlfluff/sqlfluff/pull/3043) [@mrf](https://github.com/mrf)
* Add CarePay to SQLFluff in the wild [#3038](https://github.com/sqlfluff/sqlfluff/pull/3038) [@pvonglehn](https://github.com/pvonglehn)
* Postgres: Add `ON CONFLICT` Grammar [#3027](https://github.com/sqlfluff/sqlfluff/pull/3027) [@jmc-bbk](https://github.com/jmc-bbk)
* Add dialect to Docker test [#3033](https://github.com/sqlfluff/sqlfluff/pull/3033) [@tunetheweb](https://github.com/tunetheweb)

## New Contributors
* [@chrisalexeev](https://github.com/chrisalexeev) made their first contribution in [#3071](https://github.com/sqlfluff/sqlfluff/pull/3071)
* [@MartynJones87](https://github.com/MartynJones87) made their first contribution in [#3077](https://github.com/sqlfluff/sqlfluff/pull/3077)
* [@sivaraam](https://github.com/sivaraam) made their first contribution in [#3100](https://github.com/sqlfluff/sqlfluff/pull/3100)
* [@jonyscathe](https://github.com/jonyscathe) made their first contribution in [#3121](https://github.com/sqlfluff/sqlfluff/pull/3121)
* [@barunpuri](https://github.com/barunpuri) made their first contribution in [#3126](https://github.com/sqlfluff/sqlfluff/pull/3126)


## [0.12.0] - 2022-04-07

## Highlights
Major changes include:
* Dialect is now mandatory, either in command line, or in config **BREAKING CHANGE**
* Rename `spark3` dialect to `sparksql` **BREAKING CHANGE**
* L027 now checks tables references exist **BREAKING CHANGE**
* New rule L063 to allow Datatypes to have a different capitalisation policy from L010. **BREAKING CHANGE**
* Refactor and performance improvements of Delimited and L003
* Many dialect improvements and fixes

## What’s Changed
* MySQL: Allow `JOIN`s in `UPDATE` expressions [#3031](https://github.com/sqlfluff/sqlfluff/pull/3031) [@zapion](https://github.com/zapion)
* Fix bug in patch generation for segments made of templated + literal fixes [#3030](https://github.com/sqlfluff/sqlfluff/pull/3030) [@barrywhart](https://github.com/barrywhart)
* Formatters code cleanup [#3029](https://github.com/sqlfluff/sqlfluff/pull/3029) [@barrywhart](https://github.com/barrywhart)
* Postgres better `CREATE USER`/`CREATE ROLE` support [#3016](https://github.com/sqlfluff/sqlfluff/pull/3016) [@mrf](https://github.com/mrf)
* SparkSQL: Add `MERGE` syntax [#3025](https://github.com/sqlfluff/sqlfluff/pull/3025) [@PhilippLange](https://github.com/PhilippLange)
* Remove Delimited workarounds [#3024](https://github.com/sqlfluff/sqlfluff/pull/3024) [@tunetheweb](https://github.com/tunetheweb)
* Add `exclude` option for `Ref` grammar [#3028](https://github.com/sqlfluff/sqlfluff/pull/3028) [@tunetheweb](https://github.com/tunetheweb)
* SparkSQL: Adding support for Delta Lake table schema updates [#3013](https://github.com/sqlfluff/sqlfluff/pull/3013) [@R7L208](https://github.com/R7L208)
* L027: Check table aliases exists [#2998](https://github.com/sqlfluff/sqlfluff/pull/2998) [@dmohns](https://github.com/dmohns)
* Snowflake: Added support for `REMOVE` statements [#3026](https://github.com/sqlfluff/sqlfluff/pull/3026) [@WittierDinosaur](https://github.com/WittierDinosaur)
* BigQuery: Support `WEEK` function with days of weeks [#3021](https://github.com/sqlfluff/sqlfluff/pull/3021) [@tunetheweb](https://github.com/tunetheweb)
* Sparksql quoted identifier in `STRUCT` [#3023](https://github.com/sqlfluff/sqlfluff/pull/3023) [@PhilippLange](https://github.com/PhilippLange)
* Force user to specify a dialect [#2995](https://github.com/sqlfluff/sqlfluff/pull/2995) [@barrywhart](https://github.com/barrywhart)
* BigQuery: Parse `CREATE TABLE` with trailing comma [#3018](https://github.com/sqlfluff/sqlfluff/pull/3018) [@dmohns](https://github.com/dmohns)
* Snowflake: Add `IS (NOT) DISTINCT FROM` test cases [#3014](https://github.com/sqlfluff/sqlfluff/pull/3014) [@kd2718](https://github.com/kd2718)
* BigQuery: Add support for column `OPTIONS` in `STRUCT` definitions [#3017](https://github.com/sqlfluff/sqlfluff/pull/3017) [@dmohns](https://github.com/dmohns)
* PostgreSQL: added support for `CREATE ROLE` and `DROP ROLE` statements [#3010](https://github.com/sqlfluff/sqlfluff/pull/3010) [@dnim](https://github.com/dnim)
* Separate slow CI job to it's own workflow [#3012](https://github.com/sqlfluff/sqlfluff/pull/3012) [@tunetheweb](https://github.com/tunetheweb)
* SparkSQL: Test cases for Delta Variation of Writing a table [#3009](https://github.com/sqlfluff/sqlfluff/pull/3009) [@R7L208](https://github.com/R7L208)
* Snowflake: Added support for `CLUSTER BY` and other `CREATE TABLE` improvements [#3008](https://github.com/sqlfluff/sqlfluff/pull/3008) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Support `TRIM` function parameters [#3007](https://github.com/sqlfluff/sqlfluff/pull/3007) [@tunetheweb](https://github.com/tunetheweb)
* BigQuery: Support `AT TIME ZONE` in `EXTRACT` [#3004](https://github.com/sqlfluff/sqlfluff/pull/3004) [@tunetheweb](https://github.com/tunetheweb)
* BigQuery: Move some keywords to unreserved [#3002](https://github.com/sqlfluff/sqlfluff/pull/3002) [@tunetheweb](https://github.com/tunetheweb)
* BigQuery: Allow quoted variable names in `DECLARE` [#3006](https://github.com/sqlfluff/sqlfluff/pull/3006) [@dmohns](https://github.com/dmohns)
* T-SQL: allow optional `AS` keyword in parameters def [#3001](https://github.com/sqlfluff/sqlfluff/pull/3001) [@pguyot](https://github.com/pguyot)
* T-SQL: add support for `RETURNS @var TABLE` syntax [#3000](https://github.com/sqlfluff/sqlfluff/pull/3000) [@pguyot](https://github.com/pguyot)
* T-SQL: add support for parenthesized nested joins [#2993](https://github.com/sqlfluff/sqlfluff/pull/2993) [@pguyot](https://github.com/pguyot)
* dbt: Read builtins from code [#2988](https://github.com/sqlfluff/sqlfluff/pull/2988) [@dmohns](https://github.com/dmohns)
* T-SQL: fix table type in `DECLARE` statements [#2999](https://github.com/sqlfluff/sqlfluff/pull/2999) [@pguyot](https://github.com/pguyot)
* T-SQL: allow leading `GO` [#2997](https://github.com/sqlfluff/sqlfluff/pull/2997) [@pguyot](https://github.com/pguyot)
* T-SQL: add support for assignment operators [#2996](https://github.com/sqlfluff/sqlfluff/pull/2996) [@pguyot](https://github.com/pguyot)
* BigQuery: Add more `MERGE` statement variants [#2989](https://github.com/sqlfluff/sqlfluff/pull/2989) [@dmohns](https://github.com/dmohns)
* L041: Fix bug when there is a newline after the select clause modifier [#2981](https://github.com/sqlfluff/sqlfluff/pull/2981) [@jmc-bbk](https://github.com/jmc-bbk)
* Rule L045 doesn't recognise CTE usage in a subquery when rule L042 is enabled [#2980](https://github.com/sqlfluff/sqlfluff/pull/2980) [@barrywhart](https://github.com/barrywhart)
* dbt: Make `is_incremental()` defaults consistent [#2985](https://github.com/sqlfluff/sqlfluff/pull/2985) [@dmohns](https://github.com/dmohns)
* Rename Grammars for consistency [#2986](https://github.com/sqlfluff/sqlfluff/pull/2986) [@tunetheweb](https://github.com/tunetheweb)
* Added support for MySQL `UPDATE` Statements [#2982](https://github.com/sqlfluff/sqlfluff/pull/2982) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Redshift: Added `CREATE EXTERNAL SCHEMA`, bugfix in `PARTITION BY` [#2983](https://github.com/sqlfluff/sqlfluff/pull/2983) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Added `ALTER INDEX` and `REINDEX` to Postgres, Some Grammar Cleaning [#2979](https://github.com/sqlfluff/sqlfluff/pull/2979) [@WittierDinosaur](https://github.com/WittierDinosaur)
* T-SQL grammar deduplication [#2967](https://github.com/sqlfluff/sqlfluff/pull/2967) [@tunetheweb](https://github.com/tunetheweb)
* L003 Refactor [#2884](https://github.com/sqlfluff/sqlfluff/pull/2884) [@OTooleMichael](https://github.com/OTooleMichael)
* Delimited Refactor [#2831](https://github.com/sqlfluff/sqlfluff/pull/2831) [@WittierDinosaur](https://github.com/WittierDinosaur)
* SparkSQL: Support for querying snapshots when reading data with Delta Lake [#2972](https://github.com/sqlfluff/sqlfluff/pull/2972) [@R7L208](https://github.com/R7L208)
* Fix bug in L063 for BigQuery `STRUCT` params [#2975](https://github.com/sqlfluff/sqlfluff/pull/2975) [@tunetheweb](https://github.com/tunetheweb)
* Fix assertion error in dbt templater when file ends with whitespace strip (`-%}`) [#2976](https://github.com/sqlfluff/sqlfluff/pull/2976) [@barrywhart](https://github.com/barrywhart)
* Pass dbt vars to dbt [#2923](https://github.com/sqlfluff/sqlfluff/pull/2923) [@tcholewik](https://github.com/tcholewik)
* BigQuery: Add support for column `OPTIONS` [#2973](https://github.com/sqlfluff/sqlfluff/pull/2973) [@dmohns](https://github.com/dmohns)
* BigQuery: Allow expressions in `OPTIONS` clauses [#2971](https://github.com/sqlfluff/sqlfluff/pull/2971) [@dmohns](https://github.com/dmohns)
* Bump black to 22.3.0 on pre-commit [#2969](https://github.com/sqlfluff/sqlfluff/pull/2969) [@pguyot](https://github.com/pguyot)
* T-SQL: Redefine `DatatypeIdentifierSegment` [#2959](https://github.com/sqlfluff/sqlfluff/pull/2959) [@alanmcruickshank](https://github.com/alanmcruickshank)
* T-SQL: Add support for `WAITFOR` statement [#2968](https://github.com/sqlfluff/sqlfluff/pull/2968) [@pguyot](https://github.com/pguyot)
* T-SQL: Add `WHILE` statement support [#2966](https://github.com/sqlfluff/sqlfluff/pull/2966) [@pguyot](https://github.com/pguyot)
* T-SQL: `INTO` is optional within `INSERT` statement [#2963](https://github.com/sqlfluff/sqlfluff/pull/2963) [@pguyot](https://github.com/pguyot)
* Add basic `IS (NOT) DISTINCT FROM` support in most dialects [#2962](https://github.com/sqlfluff/sqlfluff/pull/2962) [@tunetheweb](https://github.com/tunetheweb)
* SparkSQL: Create Table Delta Lake Variant [#2954](https://github.com/sqlfluff/sqlfluff/pull/2954) [@R7L208](https://github.com/R7L208)
* T-SQL: Add support for `CREATE`/`DROP`/`DISABLE` `TRIGGER` [#2957](https://github.com/sqlfluff/sqlfluff/pull/2957) [@tunetheweb](https://github.com/tunetheweb)
* Bug: L042 modifies parse tree even during "lint" [#2955](https://github.com/sqlfluff/sqlfluff/pull/2955) [@barrywhart](https://github.com/barrywhart)
* Allow multiple post function clauses in Postgres and Redshift [#2952](https://github.com/sqlfluff/sqlfluff/pull/2952) [@aviv](https://github.com/aviv)
* Fix bug in L022 for trailing comments in CTE [#2946](https://github.com/sqlfluff/sqlfluff/pull/2946) [@tunetheweb](https://github.com/tunetheweb)
* More dialect checking, fixes, inheritance cleanup [#2942](https://github.com/sqlfluff/sqlfluff/pull/2942) [@barrywhart](https://github.com/barrywhart)
* T-SQL: Support `OUTPUT` Params and `GOTO` Statements [#2949](https://github.com/sqlfluff/sqlfluff/pull/2949) [@tunetheweb](https://github.com/tunetheweb)
* BREAKING CHANGE: change existing dialect name from `spark3` to `sparksql` [#2924](https://github.com/sqlfluff/sqlfluff/pull/2924) [@R7L208](https://github.com/R7L208)
* Add Symend to SQLFluff In The Wild [#2940](https://github.com/sqlfluff/sqlfluff/pull/2940) [@HeyZiko](https://github.com/HeyZiko)
* Simplify segment creation and inheritance in dialects [#2933](https://github.com/sqlfluff/sqlfluff/pull/2933) [@barrywhart](https://github.com/barrywhart)
* Snowflake: Add `ALTER STREAM` support [#2939](https://github.com/sqlfluff/sqlfluff/pull/2939) [@HeyZiko](https://github.com/HeyZiko)
* T-SQL: Handle multiple nested joins [#2938](https://github.com/sqlfluff/sqlfluff/pull/2938) [@tunetheweb](https://github.com/tunetheweb)
* Snowflake: Add `CREATE STREAM` support [#2936](https://github.com/sqlfluff/sqlfluff/pull/2936) [@HeyZiko](https://github.com/HeyZiko)
* T-SQL: Support nested joins [#2928](https://github.com/sqlfluff/sqlfluff/pull/2928) [@tunetheweb](https://github.com/tunetheweb)
* To replace base dialect segment class, must subclass or provide same stuff [#2930](https://github.com/sqlfluff/sqlfluff/pull/2930) [@barrywhart](https://github.com/barrywhart)
* Add new rule L063 to allow separate capitalisation policy for Datatypes [#2931](https://github.com/sqlfluff/sqlfluff/pull/2931) [@tunetheweb](https://github.com/tunetheweb)
* Adds support for column definitions in table alias expressions [#2932](https://github.com/sqlfluff/sqlfluff/pull/2932) [@derickl](https://github.com/derickl)
* BigQuery: support numeric aliases in `UNPIVOT` clauses [#2925](https://github.com/sqlfluff/sqlfluff/pull/2925) [@tunetheweb](https://github.com/tunetheweb)
* T-SQL: Supported nested `MERGE` statements [#2926](https://github.com/sqlfluff/sqlfluff/pull/2926) [@tunetheweb](https://github.com/tunetheweb)

## New Contributors
* [@HeyZiko](https://github.com/HeyZiko) made their first contribution in [#2936](https://github.com/sqlfluff/sqlfluff/pull/2936)
* [@aviv](https://github.com/aviv) made their first contribution in [#2952](https://github.com/sqlfluff/sqlfluff/pull/2952)
* [@pguyot](https://github.com/pguyot) made their first contribution in [#2963](https://github.com/sqlfluff/sqlfluff/pull/2963)
* [@dmohns](https://github.com/dmohns) made their first contribution in [#2971](https://github.com/sqlfluff/sqlfluff/pull/2971)
* [@tcholewik](https://github.com/tcholewik) made their first contribution in [#2923](https://github.com/sqlfluff/sqlfluff/pull/2923)
* [@jmc-bbk](https://github.com/jmc-bbk) made their first contribution in [#2981](https://github.com/sqlfluff/sqlfluff/pull/2981)
* [@dnim](https://github.com/dnim) made their first contribution in [#3010](https://github.com/sqlfluff/sqlfluff/pull/3010)
* [@kd2718](https://github.com/kd2718) made their first contribution in [#3014](https://github.com/sqlfluff/sqlfluff/pull/3014)
* [@mrf](https://github.com/mrf) made their first contribution in [#3016](https://github.com/sqlfluff/sqlfluff/pull/3016)
* [@zapion](https://github.com/zapion) made their first contribution in [#3031](https://github.com/sqlfluff/sqlfluff/pull/3031)

## [0.11.2] - 2022-03-25

## What’s Changed
* Added Support For Snowflake Inline Comments [#2919](https://github.com/sqlfluff/sqlfluff/pull/2919) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Spark3: Fix bug which did not allow multiple joins [#2917](https://github.com/sqlfluff/sqlfluff/pull/2917) [@tunetheweb](https://github.com/tunetheweb)
* Added Snowflake Alter View Support [#2915](https://github.com/sqlfluff/sqlfluff/pull/2915) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Adjust L010 to ignore nulls and booleans covered by L040 [#2913](https://github.com/sqlfluff/sqlfluff/pull/2913) [@tunetheweb](https://github.com/tunetheweb)
* Fix bug where L043 corrupts SQL [#2908](https://github.com/sqlfluff/sqlfluff/pull/2908) [@barrywhart](https://github.com/barrywhart)
* Jinja: Add support for Block Assignments [#2907](https://github.com/sqlfluff/sqlfluff/pull/2907) [@barrywhart](https://github.com/barrywhart)
* L042 fix fails with missing function `get_identifier()` on Postgres, Redshift dialects [#2899](https://github.com/sqlfluff/sqlfluff/pull/2899) [@barrywhart](https://github.com/barrywhart)
* BigQuery: Better Set Operators support [#2901](https://github.com/sqlfluff/sqlfluff/pull/2901) [@tunetheweb](https://github.com/tunetheweb)
* Hive: support for complex types in `cast` `rowtype` definition [#2896](https://github.com/sqlfluff/sqlfluff/pull/2896) [@KulykDmytro](https://github.com/KulykDmytro)
* Hive: added `json` type support [#2894](https://github.com/sqlfluff/sqlfluff/pull/2894) [@KulykDmytro](https://github.com/KulykDmytro)
* Hive: fix incorrect L027 error for rowtype attribute name [#2893](https://github.com/sqlfluff/sqlfluff/pull/2893) [@KulykDmytro](https://github.com/KulykDmytro)
* Hive: Add `ARRAY` support [#2891](https://github.com/sqlfluff/sqlfluff/pull/2891) [@tunetheweb](https://github.com/tunetheweb)
* Implemented `PIVOT`/`UNPIVOT` Redshift + Fixed Snowflake Bug + Standardized `PIVOT`/`UNPIVOT` Parsing [#2888](https://github.com/sqlfluff/sqlfluff/pull/2888) [@PLBMR](https://github.com/PLBMR)
* Fix AssertionError in dbt templater when file ends with multiple newlines [#2887](https://github.com/sqlfluff/sqlfluff/pull/2887) [@barrywhart](https://github.com/barrywhart)
* Hive: Row typecasting in `cast` function [#2889](https://github.com/sqlfluff/sqlfluff/pull/2889) [@KulykDmytro](https://github.com/KulykDmytro)
* dbt templater should gracefully skip macro files [#2886](https://github.com/sqlfluff/sqlfluff/pull/2886) [@barrywhart](https://github.com/barrywhart)
* Disable L031 on BigQuery due to complex backtick / project name behavior [#2882](https://github.com/sqlfluff/sqlfluff/pull/2882) [@barrywhart](https://github.com/barrywhart)
* Documentation: Update dbt templater docs with more detail about pros and cons [#2885](https://github.com/sqlfluff/sqlfluff/pull/2885) [@barrywhart](https://github.com/barrywhart)
* BigQuery: Better `STRUCT` Array Support [#2881](https://github.com/sqlfluff/sqlfluff/pull/2881) [@tunetheweb](https://github.com/tunetheweb)
* L042: Detect violations when column is templated [#2879](https://github.com/sqlfluff/sqlfluff/pull/2879) [@barrywhart](https://github.com/barrywhart)
* Improve parsing of `BETWEEN` statements [#2878](https://github.com/sqlfluff/sqlfluff/pull/2878) [@MarcAntoineSchmidtQC](https://github.com/MarcAntoineSchmidtQC)

## [0.11.1] - 2022-03-17

## Highlights
Major changes include:
* A number of changes to `fix` code to make these more robust
* Improvements to templating blocks
* `generate_parse_fixture_yml` options to allow quicker, partial regeneration of YML files
* Numerous rule fixes including adding auto fix to L042
* Numerous grammar changes

## What’s Changed
* Spark3: Support for `SHOW` statements [#2864](https://github.com/sqlfluff/sqlfluff/pull/2864) [@R7L208](https://github.com/R7L208)
* Add Markerr to list of organizations using SQLFluff in the wild  [#2874](https://github.com/sqlfluff/sqlfluff/pull/2874) [@kdw2126](https://github.com/kdw2126)
* Refactor JinjaTracer: Split into two classes, break up `_slice_template()` function [#2870](https://github.com/sqlfluff/sqlfluff/pull/2870) [@barrywhart](https://github.com/barrywhart)
* BigQuery: support Parameterized Numeric Literals [#2872](https://github.com/sqlfluff/sqlfluff/pull/2872) [@tunetheweb](https://github.com/tunetheweb)
* L042 autofix [#2860](https://github.com/sqlfluff/sqlfluff/pull/2860) [@OTooleMichael](https://github.com/OTooleMichael)
* Redshift: transaction statement [#2852](https://github.com/sqlfluff/sqlfluff/pull/2852) [@rpr-ableton](https://github.com/rpr-ableton)
* JinjaTracer fix for endif/endfor inside "set" or "macro" blocks [#2868](https://github.com/sqlfluff/sqlfluff/pull/2868) [@barrywhart](https://github.com/barrywhart)
* L009: Handle adding newline after `{% endif %}` at end of file [#2862](https://github.com/sqlfluff/sqlfluff/pull/2862) [@barrywhart](https://github.com/barrywhart)
* Redshift: Add support for `AT TIME ZONE` [#2863](https://github.com/sqlfluff/sqlfluff/pull/2863) [@tunetheweb](https://github.com/tunetheweb)
* L032 bug fix and fix improvement [#2859](https://github.com/sqlfluff/sqlfluff/pull/2859) [@OTooleMichael](https://github.com/OTooleMichael)
* Refactor JinjaTracer; store lex output as individual strings where possible [#2856](https://github.com/sqlfluff/sqlfluff/pull/2856) [@barrywhart](https://github.com/barrywhart)
* Add ability to regenerate subsets of fixture YAMLs (by dialect, or new only) [#2850](https://github.com/sqlfluff/sqlfluff/pull/2850) [@OTooleMichael](https://github.com/OTooleMichael)
* Fix bug with Jinja and dbt `{% set %}` blocks [#2849](https://github.com/sqlfluff/sqlfluff/pull/2849) [@barrywhart](https://github.com/barrywhart)
* Bug fix: `ValueError: Position Not Found for lint/parse/fix` in JinjaTracer [#2846](https://github.com/sqlfluff/sqlfluff/pull/2846) [@barrywhart](https://github.com/barrywhart)
* Reduce unnecessary setting run ci [#2847](https://github.com/sqlfluff/sqlfluff/pull/2847) [@zhongjiajie](https://github.com/zhongjiajie)
* Spark3: statements to `SET` and `RESET` spark runtime configurations [#2839](https://github.com/sqlfluff/sqlfluff/pull/2839) [@R7L208](https://github.com/R7L208)
* BigQuery - prevent L006 flagging hyphenated table references [#2842](https://github.com/sqlfluff/sqlfluff/pull/2842) [@tunetheweb](https://github.com/tunetheweb)
* T-SQL fix `CONVERT` function definition [#2843](https://github.com/sqlfluff/sqlfluff/pull/2843) [@tunetheweb](https://github.com/tunetheweb)
* Change rule test script from bash to python [#2840](https://github.com/sqlfluff/sqlfluff/pull/2840) [@OTooleMichael](https://github.com/OTooleMichael)
* Spark3: Support `DESCRIBE` statement [#2837](https://github.com/sqlfluff/sqlfluff/pull/2837) [@R7L208](https://github.com/R7L208)
* Spark3: Refactor `REFRESH` statements into one class [#2838](https://github.com/sqlfluff/sqlfluff/pull/2838) [@R7L208](https://github.com/R7L208)
* Prevent rules incorrectly returning conflicting fixes to same position [#2830](https://github.com/sqlfluff/sqlfluff/pull/2830) [@barrywhart](https://github.com/barrywhart)
* Redshift and BigQuery: Update dateparts values and functions  [#2829](https://github.com/sqlfluff/sqlfluff/pull/2829) [@rpr-ableton](https://github.com/rpr-ableton)
* MySQL add `NOW` support [#2825](https://github.com/sqlfluff/sqlfluff/pull/2825) [@tunetheweb](https://github.com/tunetheweb)
* MySQL `DELETE FROM` support [#2823](https://github.com/sqlfluff/sqlfluff/pull/2823) [@tunetheweb](https://github.com/tunetheweb)
* Rule L059 bug with `IF` [#2824](https://github.com/sqlfluff/sqlfluff/pull/2824) [@tunetheweb](https://github.com/tunetheweb)
* Prevent exceptions when running `fix` on dialect fixtures [#2818](https://github.com/sqlfluff/sqlfluff/pull/2818) [@tunetheweb](https://github.com/tunetheweb)
* Spark3: Support to handle `CACHE` AND `UNCACHE` auxiliary statements [#2814](https://github.com/sqlfluff/sqlfluff/pull/2814) [@R7L208](https://github.com/R7L208)
* Fix L036 error on `CREATE VIEW AS SELECT` [#2816](https://github.com/sqlfluff/sqlfluff/pull/2816) [@tunetheweb](https://github.com/tunetheweb)
* Fixes for the new post-fix parse check [#2813](https://github.com/sqlfluff/sqlfluff/pull/2813) [@barrywhart](https://github.com/barrywhart)
* Add initial `MERGE` syntax to most dialects [#2807](https://github.com/sqlfluff/sqlfluff/pull/2807) [@PhilippLange](https://github.com/PhilippLange)
* Automated tests should fail if a lint fix introduces a parse error [#2809](https://github.com/sqlfluff/sqlfluff/pull/2809) [@barrywhart](https://github.com/barrywhart)

## New Contributors
* [@kdw2126](https://github.com/kdw2126) made their first contribution in [#2874](https://github.com/sqlfluff/sqlfluff/pull/2874)

## [0.11.0] - 2022-03-07

## Highlights
Major changes include:
* Changes rule L030 to use `extended_capitalisation_policy` to support PascalCase **BREAKING CHANGE**
* Fixes dbt error on ephemeral models
* Log warnings for fixes that seem to corrupt the parse SQL as may cause incorrect fixes in other rules.
* Bug fix to rule L011 for `implicit` aliases
* Bug fix to rule L019 for commas besides templated code
* Rule L051 can now optionally be applied to `LEFT`/`RIGHT`/`OUTER JOIN`s
* Improvements to Test Suite
* Many dialect improvements

## What’s Changed
* Exasol: Fix `INTERVAL` literals / expression [#2804](https://github.com/sqlfluff/sqlfluff/pull/2804) [@sti0](https://github.com/sti0)
* Exasol: Add `IDLE_TIMEOUT` and `SNAPSHOT_MODE` [#2805](https://github.com/sqlfluff/sqlfluff/pull/2805) [@sti0](https://github.com/sti0)
* Exasol: Support value range clause within `INSERT` statements (7.1+) [#2802](https://github.com/sqlfluff/sqlfluff/pull/2802) [@sti0](https://github.com/sti0)
* Exasol: Add lua adapter scripts (7.1+) [#2801](https://github.com/sqlfluff/sqlfluff/pull/2801) [@sti0](https://github.com/sti0)
* Exasol: Add openid support for create/alter user (7.1+) [#2800](https://github.com/sqlfluff/sqlfluff/pull/2800) [@sti0](https://github.com/sti0)
* Exasol: New consumer group params and unreserved keywords (7.1+) [#2799](https://github.com/sqlfluff/sqlfluff/pull/2799) [@sti0](https://github.com/sti0)
* Snowflake: Complete `INSERT` grammar [#2798](https://github.com/sqlfluff/sqlfluff/pull/2798) [@jpy-git](https://github.com/jpy-git)
* Fix Postgres `VALUES`, make Spark3 `VALUES` consistent [#2797](https://github.com/sqlfluff/sqlfluff/pull/2797) [@jpy-git](https://github.com/jpy-git)
* Postgres: `INSERT DEFAULT` value [#2796](https://github.com/sqlfluff/sqlfluff/pull/2796) [@jpy-git](https://github.com/jpy-git)
* Postgres: Make `AS` optional in Postgres `DELETE` [#2794](https://github.com/sqlfluff/sqlfluff/pull/2794) [@jpy-git](https://github.com/jpy-git)
* BigQuery support `UNEST` aliases [#2793](https://github.com/sqlfluff/sqlfluff/pull/2793) [@tunetheweb](https://github.com/tunetheweb)
* Postgres: Add all range operators [#2789](https://github.com/sqlfluff/sqlfluff/pull/2789) [@jpy-git](https://github.com/jpy-git)
* Snowflake: Complete `DELETE FROM` grammar [#2792](https://github.com/sqlfluff/sqlfluff/pull/2792) [@jpy-git](https://github.com/jpy-git)
* Postgres: Complete `DELETE FROM` grammar [#2791](https://github.com/sqlfluff/sqlfluff/pull/2791) [@jpy-git](https://github.com/jpy-git)
* Postgres: Add `RETURNING` grammar to `INSERT INTO` statement [#2790](https://github.com/sqlfluff/sqlfluff/pull/2790) [@jpy-git](https://github.com/jpy-git)
* Snowflake: Complete `PATTERN` grammar [#2788](https://github.com/sqlfluff/sqlfluff/pull/2788) [@jpy-git](https://github.com/jpy-git)
* Redshift: add `[ALTER/CREATE/DROP] PROCEDURE` segments [#2774](https://github.com/sqlfluff/sqlfluff/pull/2774) [@rpr-ableton](https://github.com/rpr-ableton)
* Spark3: Support for `ANALYZE TABLE` statement [#2780](https://github.com/sqlfluff/sqlfluff/pull/2780) [@R7L208](https://github.com/R7L208)
* Snowflake: Add `MATCH_RECOGNIZE` clause [#2781](https://github.com/sqlfluff/sqlfluff/pull/2781) [@jpy-git](https://github.com/jpy-git)
* Snowflake: Complete `LIMIT` grammar [#2784](https://github.com/sqlfluff/sqlfluff/pull/2784) [@jpy-git](https://github.com/jpy-git)
* Rough autofix for L028 [#2757](https://github.com/sqlfluff/sqlfluff/pull/2757) [@OTooleMichael](https://github.com/OTooleMichael)
* Spark3 bug: Create with complex data types (#2761) [#2782](https://github.com/sqlfluff/sqlfluff/pull/2782) [@PhilippLange](https://github.com/PhilippLange)
* Snowflake: Complete `LIKE` grammar [#2779](https://github.com/sqlfluff/sqlfluff/pull/2779) [@jpy-git](https://github.com/jpy-git)
* Spark3: Auxiliary`FILE` and `JAR` statements [#2778](https://github.com/sqlfluff/sqlfluff/pull/2778) [@R7L208](https://github.com/R7L208)
* Snowflake: Refine `SET`/`UNSET` `MASKING POLICY` grammar [#2775](https://github.com/sqlfluff/sqlfluff/pull/2775) [@jpy-git](https://github.com/jpy-git)
* L049 bug: correct over zealous `=` --> `IS` [#2760](https://github.com/sqlfluff/sqlfluff/pull/2760) [@OTooleMichael](https://github.com/OTooleMichael)
* Make extension case insensitive [#2773](https://github.com/sqlfluff/sqlfluff/pull/2773) [@tunetheweb](https://github.com/tunetheweb)
* Snowflake: Add dollar quoted string literal [#2770](https://github.com/sqlfluff/sqlfluff/pull/2770) [@jpy-git](https://github.com/jpy-git)
* Bug fix: L036 corrupts `SELECT DISTINCT id` query [#2768](https://github.com/sqlfluff/sqlfluff/pull/2768) [@barrywhart](https://github.com/barrywhart)
* Snowflake: Add `CHANGES` clause [#2764](https://github.com/sqlfluff/sqlfluff/pull/2764) [@jpy-git](https://github.com/jpy-git)
* Spark3: Support for `EXPLAIN` statement [#2767](https://github.com/sqlfluff/sqlfluff/pull/2767) [@R7L208](https://github.com/R7L208)
* Snowflake: Add `CONNECT BY` clause [#2763](https://github.com/sqlfluff/sqlfluff/pull/2763) [@jpy-git](https://github.com/jpy-git)
* Spark3: Support for `TRANSFORM` clause [#2762](https://github.com/sqlfluff/sqlfluff/pull/2762) [@R7L208](https://github.com/R7L208)
* Snowflake: Fix `GROUP BY {CUBE|ROLLUP|GROUPING SETS}` parsing [#2759](https://github.com/sqlfluff/sqlfluff/pull/2759) [@jpy-git](https://github.com/jpy-git)
* BigQuery: allow identifiers starting with dash [#2756](https://github.com/sqlfluff/sqlfluff/pull/2756) [@tunetheweb](https://github.com/tunetheweb)
* Add `ignore_words` options to L057 and L059 [#2753](https://github.com/sqlfluff/sqlfluff/pull/2753) [@tunetheweb](https://github.com/tunetheweb)
* L012 bug fix for T-SQL alternative alias types [#2750](https://github.com/sqlfluff/sqlfluff/pull/2750) [@tunetheweb](https://github.com/tunetheweb)
* Spark3: Support for `PIVOT` clause [#2752](https://github.com/sqlfluff/sqlfluff/pull/2752) [@R7L208](https://github.com/R7L208)
* Update Redshift reserved keywords list [#2751](https://github.com/sqlfluff/sqlfluff/pull/2751) [@rpr-ableton](https://github.com/rpr-ableton)
* L007 autofix [#2735](https://github.com/sqlfluff/sqlfluff/pull/2735) [@OTooleMichael](https://github.com/OTooleMichael)
* L032 fixable in easy cases [#2737](https://github.com/sqlfluff/sqlfluff/pull/2737) [@OTooleMichael](https://github.com/OTooleMichael)
* Fix dbt templater runtime error in `inject_ctes_into_sql()` [#2748](https://github.com/sqlfluff/sqlfluff/pull/2748) [@barrywhart](https://github.com/barrywhart)
* L059: Exasol: Allow quotes around passwords in `CREATE USER` [#2744](https://github.com/sqlfluff/sqlfluff/pull/2744) [@sti0](https://github.com/sti0)
* Improve docs for `load_macros_from_path` [#2743](https://github.com/sqlfluff/sqlfluff/pull/2743) [@barrywhart](https://github.com/barrywhart)
* Make L045 (Query defines a CTE but does not use it) case insensitive [#2746](https://github.com/sqlfluff/sqlfluff/pull/2746) [@barrywhart](https://github.com/barrywhart)
* Add L049 test for T-SQL alternate alias syntax (`=`) [#2745](https://github.com/sqlfluff/sqlfluff/pull/2745) [@barrywhart](https://github.com/barrywhart)
* `BaseSegment.pos_marker` is typed as non optional but sometimes set to `None` [#2741](https://github.com/sqlfluff/sqlfluff/pull/2741) [@barrywhart](https://github.com/barrywhart)
* Support Pascal case for L030 [#2739](https://github.com/sqlfluff/sqlfluff/pull/2739) [@tunetheweb](https://github.com/tunetheweb)
* Postgres, Redshift: Support `SIMILAR TO` pattern matching expressions [#2732](https://github.com/sqlfluff/sqlfluff/pull/2732) [@PLBMR](https://github.com/PLBMR)
* Forgive shorthand cast only / bracket only expressions from L013 [#2729](https://github.com/sqlfluff/sqlfluff/pull/2729) [@OTooleMichael](https://github.com/OTooleMichael)
* L052: Refactor `_eval()` into individual functions to improve readability [#2733](https://github.com/sqlfluff/sqlfluff/pull/2733) [@barrywhart](https://github.com/barrywhart)
* L018: Move closing parenthesis to next line [#2734](https://github.com/sqlfluff/sqlfluff/pull/2734) [@barrywhart](https://github.com/barrywhart)
* Improve rule yaml tests: assert that `fix_str` passes the rule [#2624](https://github.com/sqlfluff/sqlfluff/pull/2624) [@juhoautio](https://github.com/juhoautio)
*  Extend rule L051 to `LEFT`/`RIGHT`/`OUTER` `JOIN`s [#2719](https://github.com/sqlfluff/sqlfluff/pull/2719) [@rpr-ableton](https://github.com/rpr-ableton)
* T-SQL: Allow aliases with `=` [#2727](https://github.com/sqlfluff/sqlfluff/pull/2727) [@fdw](https://github.com/fdw)
* T-SQL: Support table variables [#2728](https://github.com/sqlfluff/sqlfluff/pull/2728) [@fdw](https://github.com/fdw)
* Support for checking violations in YAML rule tests [#2718](https://github.com/sqlfluff/sqlfluff/pull/2718) [@juhoautio](https://github.com/juhoautio)
* Roll back PR #2610 [#2726](https://github.com/sqlfluff/sqlfluff/pull/2726) [@barrywhart](https://github.com/barrywhart)
* Redshift: Allow whitespace around cast operators [#2721](https://github.com/sqlfluff/sqlfluff/pull/2721) [@PLBMR](https://github.com/PLBMR)
* Support database links in Oracle [#2725](https://github.com/sqlfluff/sqlfluff/pull/2725) [@tunetheweb](https://github.com/tunetheweb)
* Rule L019: Ignore comma placement violations if the adjacent code is templated [#2717](https://github.com/sqlfluff/sqlfluff/pull/2717) [@barrywhart](https://github.com/barrywhart)
* T-SQL: Add drop constraint syntax [#2724](https://github.com/sqlfluff/sqlfluff/pull/2724) [@fdw](https://github.com/fdw)
* ANSI: Support optionally bracketed CTE [#2716](https://github.com/sqlfluff/sqlfluff/pull/2716) [@OTooleMichael](https://github.com/OTooleMichael)
* Spark3: Test cases for `CASE` clause [#2714](https://github.com/sqlfluff/sqlfluff/pull/2714) [@R7L208](https://github.com/R7L208)
* Spark3: Support for `WINDOW` functions [#2711](https://github.com/sqlfluff/sqlfluff/pull/2711) [@R7L208](https://github.com/R7L208)
* T-SQL: Add variables as options for `RAISERROR` parameters [#2709](https://github.com/sqlfluff/sqlfluff/pull/2709) [@jpers36](https://github.com/jpers36)
* T-SQL: Add `OPTION` clause to `UPDATE` [#2707](https://github.com/sqlfluff/sqlfluff/pull/2707) [@jpers36](https://github.com/jpers36)
* Spark3: Test cases for `WHERE` clause [#2704](https://github.com/sqlfluff/sqlfluff/pull/2704) [@R7L208](https://github.com/R7L208)
* Spark3: test cases for Table-Valued Functions [#2703](https://github.com/sqlfluff/sqlfluff/pull/2703) [@R7L208](https://github.com/R7L208)
* T-SQL: Allow for optionally bracketed `PARTITION BY` elements [#2702](https://github.com/sqlfluff/sqlfluff/pull/2702) [@jpers36](https://github.com/jpers36)
* T-SQL: Fix `SET TRANSACTION ISOLATION LEVEL` parsing [#2701](https://github.com/sqlfluff/sqlfluff/pull/2701) [@jpers36](https://github.com/jpers36)
* Migrate tricky L004 tests to python [#2681](https://github.com/sqlfluff/sqlfluff/pull/2681) [@juhoautio](https://github.com/juhoautio)
* Core linter enhancement: Check for successful parse after applying fixes [#2657](https://github.com/sqlfluff/sqlfluff/pull/2657) [@barrywhart](https://github.com/barrywhart)
* Spark3: Support for `LATERAL VIEW` clause [#2687](https://github.com/sqlfluff/sqlfluff/pull/2687) [@R7L208](https://github.com/R7L208)
* Document python requirement for tox/mypy & remove basepython from conf [#2644](https://github.com/sqlfluff/sqlfluff/pull/2644) [@juhoautio](https://github.com/juhoautio)
* Fix rule L011 for implicit aliases [#2683](https://github.com/sqlfluff/sqlfluff/pull/2683) [@tunetheweb](https://github.com/tunetheweb)
* Pin markupsafe to prevent CI failures [#2685](https://github.com/sqlfluff/sqlfluff/pull/2685) [@tunetheweb](https://github.com/tunetheweb)
* Exasol: Allow `CROSS` joins [#2680](https://github.com/sqlfluff/sqlfluff/pull/2680) [@sti0](https://github.com/sti0)
* Exasol: Improve function formatting [#2678](https://github.com/sqlfluff/sqlfluff/pull/2678) [@sti0](https://github.com/sti0)
* T-SQL: Add indentation for `CREATE` `INDEX`/`STATISTICS` [#2679](https://github.com/sqlfluff/sqlfluff/pull/2679) [@jpers36](https://github.com/jpers36)
* Spark3: Support for `TABLESAMPLE` clause [#2674](https://github.com/sqlfluff/sqlfluff/pull/2674) [@R7L208](https://github.com/R7L208)
* T-SQL: Improve `RAISERROR` functionality [#2672](https://github.com/sqlfluff/sqlfluff/pull/2672) [@jpers36](https://github.com/jpers36)
* Snowflake dialect update for `MERGE INTO` predicates [#2670](https://github.com/sqlfluff/sqlfluff/pull/2670) [@The-Loud](https://github.com/The-Loud)
* Assert that fix_str is set [#2663](https://github.com/sqlfluff/sqlfluff/pull/2663) [@juhoautio](https://github.com/juhoautio)

## New Contributors
* [@The-Loud](https://github.com/The-Loud) made their first contribution in [#2670](https://github.com/sqlfluff/sqlfluff/pull/2670)
* [@OTooleMichael](https://github.com/OTooleMichael) made their first contribution in [#2716](https://github.com/sqlfluff/sqlfluff/pull/2716)
* [@PhilippLange](https://github.com/PhilippLange) made their first contribution in [#2782](https://github.com/sqlfluff/sqlfluff/pull/2782)

## [0.10.1] - 2022-02-15

## Highlights
Major changes include:
* Improvements to rules L023, L045, L048, L052, L059 to make them more accurate.
* If `sqlfluff fix` cannot find a stable fix after `runaway_limit` iterations (default 10) then no fixes will be applied.
* Addition of `--write-output` config to command line so prevent errors corrupting output.
* Various dialect improvements


## What’s Changed
* Redshift: Support DATETIME as a valid datatype [#2665](https://github.com/sqlfluff/sqlfluff/pull/2665) [@PLBMR](https://github.com/PLBMR)
* Support L033 for RedShift [#2661](https://github.com/sqlfluff/sqlfluff/pull/2661) [@tunetheweb](https://github.com/tunetheweb)
* Fix parsing types and add check to test in future [#2652](https://github.com/sqlfluff/sqlfluff/pull/2652) [@tunetheweb](https://github.com/tunetheweb)
* Spark3: Support for `SORT BY` Clause [#2651](https://github.com/sqlfluff/sqlfluff/pull/2651) [@R7L208](https://github.com/R7L208)
* Migrate issue template from markdown to yaml [#2626](https://github.com/sqlfluff/sqlfluff/pull/2626) [@zhongjiajie](https://github.com/zhongjiajie)
* L048 - handle more statements and exclude casting operators [#2642](https://github.com/sqlfluff/sqlfluff/pull/2642) [@tunetheweb](https://github.com/tunetheweb)
* MySQL support `CURRENT_TIMESTAMP()` in `CREATE TABLE` [#2648](https://github.com/sqlfluff/sqlfluff/pull/2648) [@tunetheweb](https://github.com/tunetheweb)
* Postgres enhanced `DELETE FROM` syntax [#2643](https://github.com/sqlfluff/sqlfluff/pull/2643) [@tunetheweb](https://github.com/tunetheweb)
* Bug fix: L025 should consider BigQuery `QUALIFY` clause [#2647](https://github.com/sqlfluff/sqlfluff/pull/2647) [@barrywhart](https://github.com/barrywhart)
* Bug fix: L025 overlooking `JOIN ON` clause if join expression in parentheses [#2645](https://github.com/sqlfluff/sqlfluff/pull/2645) [@barrywhart](https://github.com/barrywhart)
* L045 not reporting unused CTEs if the query uses templating [#2641](https://github.com/sqlfluff/sqlfluff/pull/2641) [@barrywhart](https://github.com/barrywhart)
* Fix IndexError in L001 [#2640](https://github.com/sqlfluff/sqlfluff/pull/2640) [@barrywhart](https://github.com/barrywhart)
* L052: If require_final_semicolon is set, ensure semicolon after ALL statements [#2610](https://github.com/sqlfluff/sqlfluff/pull/2610) [@barrywhart](https://github.com/barrywhart)
* L023 to also fix extra newlines in CTE [#2623](https://github.com/sqlfluff/sqlfluff/pull/2623) [@juhoautio](https://github.com/juhoautio)
* Spark3: Enhancements for Set Operators [#2622](https://github.com/sqlfluff/sqlfluff/pull/2622) [@R7L208](https://github.com/R7L208)
* Doc a better choice for default env [#2630](https://github.com/sqlfluff/sqlfluff/pull/2630) [@juhoautio](https://github.com/juhoautio)
* Ensure ordering of fix compatible and config in rules docs [#2620](https://github.com/sqlfluff/sqlfluff/pull/2620) [@zhongjiajie](https://github.com/zhongjiajie)
* Pin python version for tox -e mypy [#2629](https://github.com/sqlfluff/sqlfluff/pull/2629) [@juhoautio](https://github.com/juhoautio)
* Hitting the linter loop limit should be treated as an error [#2628](https://github.com/sqlfluff/sqlfluff/pull/2628) [@barrywhart](https://github.com/barrywhart)
* Allow file output directly from cli [#2625](https://github.com/sqlfluff/sqlfluff/pull/2625) [@alanmcruickshank](https://github.com/alanmcruickshank)
* BigQuery `UNPIVOT` and `PIVOT` fixes [#2619](https://github.com/sqlfluff/sqlfluff/pull/2619) [@tunetheweb](https://github.com/tunetheweb)
* L059 quoted identifiers bug [#2614](https://github.com/sqlfluff/sqlfluff/pull/2614) [@tunetheweb](https://github.com/tunetheweb)
* Snowflake dialect: Adjust snowflake array access [#2621](https://github.com/sqlfluff/sqlfluff/pull/2621) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Spark3: Test Cases for `ORDER BY` in `SELECT` [#2618](https://github.com/sqlfluff/sqlfluff/pull/2618) [@R7L208](https://github.com/R7L208)
* Fix typos in 0.10.0 changelog [#2605](https://github.com/sqlfluff/sqlfluff/pull/2605) [@tunetheweb](https://github.com/tunetheweb)
* T-SQL: Indent `IF` clause expression segments [#2615](https://github.com/sqlfluff/sqlfluff/pull/2615) [@jpers36](https://github.com/jpers36)
* Spark3: Enhancements for `LIMIT` Clause [#2612](https://github.com/sqlfluff/sqlfluff/pull/2612) [@R7L208](https://github.com/R7L208)
* Allow Bare Functions in column constraints [#2607](https://github.com/sqlfluff/sqlfluff/pull/2607) [@tunetheweb](https://github.com/tunetheweb)
* Add Oracle at and double at sign (execution symbol) [#2608](https://github.com/sqlfluff/sqlfluff/pull/2608) [@r0fls](https://github.com/r0fls)
* Spark3: Enhancements to `LIKE` clause [#2604](https://github.com/sqlfluff/sqlfluff/pull/2604) [@R7L208](https://github.com/R7L208)

## [0.10.0] - 2022-02-10

## Highlights
Major changes include:

* Dropping support of DBT < 0.20 **BREAKING CHANGE**
* `sqlfluff fix` no will no longer fix SQL containing parsing or templating errors **BREAKING CHANGE**
* New rule L062 to allow blocking of list of configurable words (e.g. syntax, or schemas, or tables you do not want people to use)
* Lots and lots of docs improvements
* Looser requirements for `click` python package

## What’s Changed
* L046: Detect Jinja spacing issues where segment begins with literal content [#2603](https://github.com/sqlfluff/sqlfluff/pull/2603) [@barrywhart](https://github.com/barrywhart)
* MySQL Add BINARY support [#2602](https://github.com/sqlfluff/sqlfluff/pull/2602) [@tunetheweb](https://github.com/tunetheweb)
* Support indenting WINDOWS clauses and (optionally) CTEs [#2601](https://github.com/sqlfluff/sqlfluff/pull/2601) [@tunetheweb](https://github.com/tunetheweb)
* Postgres: Support expressions in arrays [#2599](https://github.com/sqlfluff/sqlfluff/pull/2599) [@tunetheweb](https://github.com/tunetheweb)
* BigQuery support Array of Structs [#2598](https://github.com/sqlfluff/sqlfluff/pull/2598) [@tunetheweb](https://github.com/tunetheweb)
* Support wildcards in triggers [#2597](https://github.com/sqlfluff/sqlfluff/pull/2597) [@tunetheweb](https://github.com/tunetheweb)
* Support CTEs in CREATE VIEW statements [#2596](https://github.com/sqlfluff/sqlfluff/pull/2596) [@tunetheweb](https://github.com/tunetheweb)
* SQLite Support more CREATE TRIGGER options [#2594](https://github.com/sqlfluff/sqlfluff/pull/2594) [@tunetheweb](https://github.com/tunetheweb)
* Snowflake: Support Column Comments in Alter Table statements [#2593](https://github.com/sqlfluff/sqlfluff/pull/2593) [@tunetheweb](https://github.com/tunetheweb)
* Redshift: Add DATETIME as reserved keyword [#2591](https://github.com/sqlfluff/sqlfluff/pull/2591) [@tunetheweb](https://github.com/tunetheweb)
* Support LIMIT and ORDER BY clauses in Values clauses [#2590](https://github.com/sqlfluff/sqlfluff/pull/2590) [@tunetheweb](https://github.com/tunetheweb)
* L016: New option "ignore_comment_clause" to ignore column COMMENTs, etc. [#2589](https://github.com/sqlfluff/sqlfluff/pull/2589) [@barrywhart](https://github.com/barrywhart)
* Bug fix: L016 ("Line is too long") should consider length of prior fixes [#2587](https://github.com/sqlfluff/sqlfluff/pull/2587) [@barrywhart](https://github.com/barrywhart)
* Add mysql INSERT ON DUPLICATE KEY [#2494](https://github.com/sqlfluff/sqlfluff/pull/2494) [@rpr-ableton](https://github.com/rpr-ableton)
* Snowflake ALTER TABLE: Add multiple columns [#2578](https://github.com/sqlfluff/sqlfluff/pull/2578) [@erevear](https://github.com/erevear)
* MySQL: UNIQUE KEY in CREATE TABLE [#2525](https://github.com/sqlfluff/sqlfluff/pull/2525) [@jpy-git](https://github.com/jpy-git)
* Spark3: JOIN clause enhancements [#2570](https://github.com/sqlfluff/sqlfluff/pull/2570) [@R7L208](https://github.com/R7L208)
* Bug fix: L003 should fix indentation for templated code [#2580](https://github.com/sqlfluff/sqlfluff/pull/2580) [@barrywhart](https://github.com/barrywhart)
* Exasol: Improve `COMMENT` and `WITH [NO] DATA` clause usage. [#2583](https://github.com/sqlfluff/sqlfluff/pull/2583) [@sti0](https://github.com/sti0)
* Exasol: Allow multiple `LOCAL` keywords in `WHERE` clause [#2582](https://github.com/sqlfluff/sqlfluff/pull/2582) [@sti0](https://github.com/sti0)
* Exasol: Allow `LOCAL` keyword within `PREFERRING` clause [#2579](https://github.com/sqlfluff/sqlfluff/pull/2579) [@sti0](https://github.com/sti0)
* Add/Improve docs for config settings: "ignore", "ignore_templated_areas" [#2574](https://github.com/sqlfluff/sqlfluff/pull/2574) [@barrywhart](https://github.com/barrywhart)
* Look for .sqlfluffignore in current directory [#2573](https://github.com/sqlfluff/sqlfluff/pull/2573) [@barrywhart](https://github.com/barrywhart)
* Snowflake: L054 should ignore "WITHIN GROUP" clauses [#2571](https://github.com/sqlfluff/sqlfluff/pull/2571) [@barrywhart](https://github.com/barrywhart)
* Redshift: Support Redshift SUPER Data Types [#2564](https://github.com/sqlfluff/sqlfluff/pull/2564) [@PLBMR](https://github.com/PLBMR)
* Capitalization rules (L010, L014, L030, L040) should ignore templated code [#2566](https://github.com/sqlfluff/sqlfluff/pull/2566) [@barrywhart](https://github.com/barrywhart)
* T-SQL: Add Frame clause unreserved keywords [#2562](https://github.com/sqlfluff/sqlfluff/pull/2562) [@jpers36](https://github.com/jpers36)
* Simple API: Fix bug where omitted parameters still override .sqlfluff [#2563](https://github.com/sqlfluff/sqlfluff/pull/2563) [@barrywhart](https://github.com/barrywhart)
* Spark3: Add Direct File Query [#2553](https://github.com/sqlfluff/sqlfluff/pull/2553) [@R7L208](https://github.com/R7L208)
* Redshift dialect: replace AnyNumberOf with AnySetOf where it makes sense [#2561](https://github.com/sqlfluff/sqlfluff/pull/2561) [@rpr-ableton](https://github.com/rpr-ableton)
* jinja and dbt templaters: More robust handling of whitespace control [#2559](https://github.com/sqlfluff/sqlfluff/pull/2559) [@barrywhart](https://github.com/barrywhart)
* Improve how "sqlfluff fix" handles templating and parse errors [#2546](https://github.com/sqlfluff/sqlfluff/pull/2546) [@barrywhart](https://github.com/barrywhart)
* Jinja and dbt templater: Fix "list index out of range" error [#2555](https://github.com/sqlfluff/sqlfluff/pull/2555) [@barrywhart](https://github.com/barrywhart)
* Fix typo in sqlfluffignore docs [#2551](https://github.com/sqlfluff/sqlfluff/pull/2551) [@tunetheweb](https://github.com/tunetheweb)
* Correct parsing for BigQuery `SELECT REPLACE` clauses. [#2550](https://github.com/sqlfluff/sqlfluff/pull/2550) [@elyobo](https://github.com/elyobo)
* Rules documentation improvements [#2542](https://github.com/sqlfluff/sqlfluff/pull/2542) [@tunetheweb](https://github.com/tunetheweb)
* Remove requirement for Click>=8 [#2547](https://github.com/sqlfluff/sqlfluff/pull/2547) [@tunetheweb](https://github.com/tunetheweb)
* Allow L059 to be configured to always prefer quoted identifiers [#2537](https://github.com/sqlfluff/sqlfluff/pull/2537) [@niconoe-](https://github.com/niconoe-)
* Adds new rule L062 to allow blocking of certain words [#2540](https://github.com/sqlfluff/sqlfluff/pull/2540) [@tunetheweb](https://github.com/tunetheweb)
* Update to latest Black, drop support for dbt < 0.20 [#2536](https://github.com/sqlfluff/sqlfluff/pull/2536) [@barrywhart](https://github.com/barrywhart)
* dbt templater: Fix bug where profile wasn't found if DBT_PROFILES_DIR contained uppercase letters [#2539](https://github.com/sqlfluff/sqlfluff/pull/2539) [@barrywhart](https://github.com/barrywhart)
* Spark3: Added segments & grammar needed for hints [#2528](https://github.com/sqlfluff/sqlfluff/pull/2528) [@R7L208](https://github.com/R7L208)
* Spark3: parse some VALUES clauses [#2245](https://github.com/sqlfluff/sqlfluff/pull/2245) [@mcannamela](https://github.com/mcannamela)
* T-SQL: Allow multiple params in SET statements [#2535](https://github.com/sqlfluff/sqlfluff/pull/2535) [@tunetheweb](https://github.com/tunetheweb)
* T-SQL: Add indentation for SET statement [#2531](https://github.com/sqlfluff/sqlfluff/pull/2531) [@jpers36](https://github.com/jpers36)
* Add additional documentation on dbt-adapter in pre-commit [#2530](https://github.com/sqlfluff/sqlfluff/pull/2530) [@robertdefilippi](https://github.com/robertdefilippi)
* T-SQL: Add indentation for UPDATE statement [#2532](https://github.com/sqlfluff/sqlfluff/pull/2532) [@jpers36](https://github.com/jpers36)
* Fix Snowflake Unordered Select Clause [#2529](https://github.com/sqlfluff/sqlfluff/pull/2529) [@tunetheweb](https://github.com/tunetheweb)
* Fix Quoted Literals for Postgres and Redshift affecting rule L039 [#2526](https://github.com/sqlfluff/sqlfluff/pull/2526) [@tunetheweb](https://github.com/tunetheweb)
* Postgres specific CTEDefinitionSegment [#2524](https://github.com/sqlfluff/sqlfluff/pull/2524) [@jpy-git](https://github.com/jpy-git)

## New Contributors
* [@robertdefilippi](https://github.com/robertdefilippi) made their first contribution in [#2530](https://github.com/sqlfluff/sqlfluff/pull/2530)
* [@niconoe-](https://github.com/niconoe-) made their first contribution in [#2537](https://github.com/sqlfluff/sqlfluff/pull/2537)
* [@elyobo](https://github.com/elyobo) made their first contribution in [#2550](https://github.com/sqlfluff/sqlfluff/pull/2550)
* [@erevear](https://github.com/erevear) made their first contribution in [#2578](https://github.com/sqlfluff/sqlfluff/pull/2578)


## [0.9.4] - 2022-01-30

## Highlights
Major changes include:

* dbt performance improvements
* Fix `click` dependency error.
* Better datepart versus identifier parsing.
* Fix some Jinja errors.
* Various grammar fixes and improvements

## What’s Changed
* Spark3: test cases for HAVING clause in SELECT statement [#2518](https://github.com/sqlfluff/sqlfluff/pull/2517) [@R7L208](https://github.com/R7L208)
* Update click version requirement in setup.cfg to match that in requirements.txt [#2518](https://github.com/sqlfluff/sqlfluff/pull/2518) [@barrywhart](https://github.com/barrywhart)
* Postgres: Implement DO Statements + Refactored Language Clause [#2511](https://github.com/sqlfluff/sqlfluff/pull/2511) [@PLBMR](https://github.com/PLBMR)
* Spark3: Support for Grouping Sets, `CUBE` and `ROLLUP` in `GROUP BY` clause of `SELECT` statement [#2505](https://github.com/sqlfluff/sqlfluff/pull/2505) [@R7L208](https://github.com/R7L208)
* Refactor date part functions [#2510](https://github.com/sqlfluff/sqlfluff/pull/2510) [@tunetheweb](https://github.com/tunetheweb)
* Postgres: EXPLAIN ANALYSE allows British spelling [#2507](https://github.com/sqlfluff/sqlfluff/pull/2507) [@jpy-git](https://github.com/jpy-git)
* "noqa": Add support for ignoring template (TMP) and parse (PRS) errors [#2509](https://github.com/sqlfluff/sqlfluff/pull/2509) [@barrywhart](https://github.com/barrywhart)
* Freeze Black due to incompatibility between 22.1 and flake8-black [#2513](https://github.com/sqlfluff/sqlfluff/pull/2513) [@tunetheweb](https://github.com/tunetheweb)
* Support NATURAL JOINS [#2506](https://github.com/sqlfluff/sqlfluff/pull/2506) [@tunetheweb](https://github.com/tunetheweb)
* dbt Docker environment: Mount the test profiles.yml at ~/.dbt [#2502](https://github.com/sqlfluff/sqlfluff/pull/2502) [@barrywhart](https://github.com/barrywhart)
* Add dbt_artifacts package to in the wild docs [#2504](https://github.com/sqlfluff/sqlfluff/pull/2504) [@NiallRees](https://github.com/NiallRees)
* Spark3: Support `DISTRIBUTE BY` clause in `SELECT` statement [#2503](https://github.com/sqlfluff/sqlfluff/pull/2503) [@R7L208](https://github.com/R7L208)
* dbt templater: For performance reasons, cache the database connection across models [#2498](https://github.com/sqlfluff/sqlfluff/pull/2498) [@barrywhart](https://github.com/barrywhart)
* Bug fix: Defining and using Jinja macro in the same file causes runtime error [#2499](https://github.com/sqlfluff/sqlfluff/pull/2499) [@barrywhart](https://github.com/barrywhart)
* Spark3: Support `CLUSTER BY` clause in `SELECT` statement [#2491](https://github.com/sqlfluff/sqlfluff/pull/2491) [@R7L208](https://github.com/R7L208)
* Grammar: Adds support for COPY statement for Postgres dialect [#2481](https://github.com/sqlfluff/sqlfluff/pull/2481) [@derickl](https://github.com/derickl)
* Add raiserror for T-SQL [#2490](https://github.com/sqlfluff/sqlfluff/pull/2490) [@fdw](https://github.com/fdw)
* Enforce parentheses for function definitions in T-SQL [#2489](https://github.com/sqlfluff/sqlfluff/pull/2489) [@fdw](https://github.com/fdw)
* Add guards to prevent rule crashes [#2488](https://github.com/sqlfluff/sqlfluff/pull/2488) [@barrywhart](https://github.com/barrywhart)

## New Contributors
* [@PLBMR](https://github.com/PLBMR) made their first contribution in [#2511](https://github.com/sqlfluff/sqlfluff/pull/2511)

## [0.9.3] - 2022-01-26

## Highlights
Major changes include:

* Add `ignore_words` option for rules L010, L014, L029, L030, L040
* Fix some issues in 0.9.2 preventing some queries linting

## What’s Changed
* Prevent L031 throwing exception on unparsable code [#2486](https://github.com/sqlfluff/sqlfluff/pull/2486) [@tunetheweb](https://github.com/tunetheweb)
* Add linting of fixtures SQL for critical rules errors to tox [#2473](https://github.com/sqlfluff/sqlfluff/pull/2473) [@tunetheweb](https://github.com/tunetheweb)
* Fix L039 for T-SQL comparison operator using space [#2485](https://github.com/sqlfluff/sqlfluff/pull/2485) [@tunetheweb](https://github.com/tunetheweb)
* Fix bug in get_alias causing rule Critical errors for T-SQL [#2479](https://github.com/sqlfluff/sqlfluff/pull/2479) [@tunetheweb](https://github.com/tunetheweb)
* Tweak GitHub templates [#2471](https://github.com/sqlfluff/sqlfluff/pull/2471) [@tunetheweb](https://github.com/tunetheweb)
* Small speed improvement to L054 [#2476](https://github.com/sqlfluff/sqlfluff/pull/2476) [@tunetheweb](https://github.com/tunetheweb)
* L003: Revisit recent change to improve speed [#2474](https://github.com/sqlfluff/sqlfluff/pull/2474) [@barrywhart](https://github.com/barrywhart)
* Fix select_crawler issue with some Exasol statements [#2470](https://github.com/sqlfluff/sqlfluff/pull/2470) [@tunetheweb](https://github.com/tunetheweb)
* Cleanup date logic by removing DatePartClause and using DatetimeUnitSegment instead [#2464](https://github.com/sqlfluff/sqlfluff/pull/2464) [@tunetheweb](https://github.com/tunetheweb)
* Fix L044 exception when final statement has no SELECT [#2468](https://github.com/sqlfluff/sqlfluff/pull/2468) [@tunetheweb](https://github.com/tunetheweb)
* Support T-SQL system variables (e.g. @@rowcount) [#2463](https://github.com/sqlfluff/sqlfluff/pull/2463) [@tunetheweb](https://github.com/tunetheweb)
* Add base rule to developing rules page [#2462](https://github.com/sqlfluff/sqlfluff/pull/2462) [@tunetheweb](https://github.com/tunetheweb)
* L003: Ignore indentation of lines that only exist in templated space [#2460](https://github.com/sqlfluff/sqlfluff/pull/2460) [@barrywhart](https://github.com/barrywhart)
* Ignore words for various rules [#2459](https://github.com/sqlfluff/sqlfluff/pull/2459) [@tunetheweb](https://github.com/tunetheweb)
* Support Foreign Key options for MySQL [#2461](https://github.com/sqlfluff/sqlfluff/pull/2461) [@tunetheweb](https://github.com/tunetheweb)
* Exclude WINDOW clauses from L054 [#2455](https://github.com/sqlfluff/sqlfluff/pull/2455) [@tunetheweb](https://github.com/tunetheweb)
* Fix bug with L026 for simple deletes [#2458](https://github.com/sqlfluff/sqlfluff/pull/2458) [@tunetheweb](https://github.com/tunetheweb)
* Spark3: test cases for Common Table Expressions [#2454](https://github.com/sqlfluff/sqlfluff/pull/2454) [@R7L208](https://github.com/R7L208)
* Fix T-SQL's IDENTITY_INSERT syntax [#2452](https://github.com/sqlfluff/sqlfluff/pull/2452) [@fdw](https://github.com/fdw)
* T-SQL: Support stored procedures in insert statements [#2451](https://github.com/sqlfluff/sqlfluff/pull/2451) [@fdw](https://github.com/fdw)
* Spark3: Support for `LOAD DATA` statements [#2450](https://github.com/sqlfluff/sqlfluff/pull/2450) [@R7L208](https://github.com/R7L208)


## [0.9.2] - 2022-01-24

## Highlights
We are pleased to include 110 improvements and fixes in this release, and welcome 7 new contributors to the code.

Major changes include:

* Initial Oracle support (note: SQL, but not PL/SQL)
* Fix more dbt 1.0.0 connection issues
* Improved configuration documentation
* New rule (L059) to flag unnecessary quoted identifiers
* New rule (L060) to prefer `COALESCE` instead of `IFNULL` or `NVL`
* New rule (L061) to prefer `!=` over `<>`
* Many rule fixes
* Many dialect improvements

## What’s Changed
* Add Postgres DROP PROCEDURE support [#2446](https://github.com/sqlfluff/sqlfluff/pull/2446) [@rpr-ableton](https://github.com/rpr-ableton)
* MySQL Alter table ADD/DROP/RENAME INDEX support [#2443](https://github.com/sqlfluff/sqlfluff/pull/2443) [@tunetheweb](https://github.com/tunetheweb)
* Add basic CREATE PROCEDURE support to Postgres [#2441](https://github.com/sqlfluff/sqlfluff/pull/2441) [@tunetheweb](https://github.com/tunetheweb)
* Indent T-SQL DECLARE and EXEC statements [#2439](https://github.com/sqlfluff/sqlfluff/pull/2439) [@tunetheweb](https://github.com/tunetheweb)
* Hive alternative types: INTEGER, DEC, NUMERIC [#2438](https://github.com/sqlfluff/sqlfluff/pull/2438) [@tunetheweb](https://github.com/tunetheweb)
* Implement Snowflake Dateparts [#2437](https://github.com/sqlfluff/sqlfluff/pull/2437) [@tunetheweb](https://github.com/tunetheweb)
* Fix rule L028 for T-SQL for params [#2442](https://github.com/sqlfluff/sqlfluff/pull/2442) [@tunetheweb](https://github.com/tunetheweb)
* Support CREATE UNIQUE INDEX [#2440](https://github.com/sqlfluff/sqlfluff/pull/2440) [@tunetheweb](https://github.com/tunetheweb)
* Make BigQuery typeless STRUCTs Expressions [#2435](https://github.com/sqlfluff/sqlfluff/pull/2435) [@tunetheweb](https://github.com/tunetheweb)
* T-SQL support default params and no RETURN value [#2434](https://github.com/sqlfluff/sqlfluff/pull/2434) [@tunetheweb](https://github.com/tunetheweb)
* "sqlfluff fix" should report any parse errors found [#2423](https://github.com/sqlfluff/sqlfluff/pull/2423) [@barrywhart](https://github.com/barrywhart)
* Redshift VACUUM support [#2433](https://github.com/sqlfluff/sqlfluff/pull/2433) [@rpr-ableton](https://github.com/rpr-ableton)
* Add Oracle PROMPT statement [#2413](https://github.com/sqlfluff/sqlfluff/pull/2413) [@r0fls](https://github.com/r0fls)
* Spark3: Support for `INSERT OVERWRITE DIRECTORY` with Hive Format [#2389](https://github.com/sqlfluff/sqlfluff/pull/2389) [@R7L208](https://github.com/R7L208)
* Exasol: Fix escaped identifiers [#2431](https://github.com/sqlfluff/sqlfluff/pull/2431) [@sti0](https://github.com/sti0)
* Exasol: Fix `LOCAL.ALIAS` Syntax [#2430](https://github.com/sqlfluff/sqlfluff/pull/2430) [@sti0](https://github.com/sti0)
* Exasol: Allow quoted identifier for various statements. [#2428](https://github.com/sqlfluff/sqlfluff/pull/2428) [@sti0](https://github.com/sti0)
* Misc grammar improvements for Snowflake [#2421](https://github.com/sqlfluff/sqlfluff/pull/2421) [@chwiese](https://github.com/chwiese)
* New rule L061 to use != over <> [#2409](https://github.com/sqlfluff/sqlfluff/pull/2409) [@sti0](https://github.com/sti0)
* Correct TRANS to TRAN [#2425](https://github.com/sqlfluff/sqlfluff/pull/2425) [@fdw](https://github.com/fdw)
* Remove the "heuristic" slicer, as it was replaced by JinjaTracer [#2422](https://github.com/sqlfluff/sqlfluff/pull/2422) [@barrywhart](https://github.com/barrywhart)
* L060: More specific description [#2419](https://github.com/sqlfluff/sqlfluff/pull/2419) [@jpy-git](https://github.com/jpy-git)
* Fix code formatting in Rule docs [#2418](https://github.com/sqlfluff/sqlfluff/pull/2418) [@tunetheweb](https://github.com/tunetheweb)
* Allow UPDATE SET statements in RedShift [#2417](https://github.com/sqlfluff/sqlfluff/pull/2417) [@tunetheweb](https://github.com/tunetheweb)
* Add Redshift cursor DECLARE, FETCH & CLOSE support [#2414](https://github.com/sqlfluff/sqlfluff/pull/2414) [@rpr-ableton](https://github.com/rpr-ableton)
* Add Redshift ANALYZE COMPRESSION support [#2412](https://github.com/sqlfluff/sqlfluff/pull/2412) [@rpr-ableton](https://github.com/rpr-ableton)
* ANSI Values statement fixes [#2404](https://github.com/sqlfluff/sqlfluff/pull/2404) [@jpy-git](https://github.com/jpy-git)
* Exasol: Overhaul drop statements [#2407](https://github.com/sqlfluff/sqlfluff/pull/2407) [@sti0](https://github.com/sti0)
* L044, L045: Handle Exasol VALUES clause [#2400](https://github.com/sqlfluff/sqlfluff/pull/2400) [@barrywhart](https://github.com/barrywhart)
* L060: Use COALESCE instead of IFNULL or NVL. [#2405](https://github.com/sqlfluff/sqlfluff/pull/2405) [@jpy-git](https://github.com/jpy-git)
* Postgres: Fix Values alias regression [#2401](https://github.com/sqlfluff/sqlfluff/pull/2401) [@jpy-git](https://github.com/jpy-git)
* Align line length in Python code to 88 characters [#2264](https://github.com/sqlfluff/sqlfluff/pull/2264) [@chwiese](https://github.com/chwiese)
* Jinja templater: Allow "load_macros_from_path" to be a comma-separated list of paths [#2387](https://github.com/sqlfluff/sqlfluff/pull/2387) [@barrywhart](https://github.com/barrywhart)
* Add "TRANS" keyword for T-SQL [#2399](https://github.com/sqlfluff/sqlfluff/pull/2399) [@fdw](https://github.com/fdw)
* Docstrings: Replace double backticks with single quote for lint results. [#2386](https://github.com/sqlfluff/sqlfluff/pull/2386) [@jpy-git](https://github.com/jpy-git)
* Spark3: Support for `INSERT OVERWRITE DIRECTORY` statements [#2385](https://github.com/sqlfluff/sqlfluff/pull/2385) [@R7L208](https://github.com/R7L208)
* Fix unnecessary white underline in doc site [#2383](https://github.com/sqlfluff/sqlfluff/pull/2383) [@tunetheweb](https://github.com/tunetheweb)
* Rolls back some code cleanup that caused coverage report to show gaps [#2384](https://github.com/sqlfluff/sqlfluff/pull/2384) [@barrywhart](https://github.com/barrywhart)
* Fix "connection already closed" issue with dbt 1.0 and dbt_utils [#2382](https://github.com/sqlfluff/sqlfluff/pull/2382) [@barrywhart](https://github.com/barrywhart)
* Spark3: Support for `INSERT [TABLE]` data manipulation statements [#2290](https://github.com/sqlfluff/sqlfluff/pull/2290) [@R7L208](https://github.com/R7L208)
* Comment out line in bug report template [#2378](https://github.com/sqlfluff/sqlfluff/pull/2378) [@jpy-git](https://github.com/jpy-git)
* Postgres: EXPLAIN statement updates [#2374](https://github.com/sqlfluff/sqlfluff/pull/2374) [@jpy-git](https://github.com/jpy-git)
* Make TABLE a non-reserved word in Postgres [#2377](https://github.com/sqlfluff/sqlfluff/pull/2377) [@tunetheweb](https://github.com/tunetheweb)
* Snowflake COLUMN is not a reserved word [#2376](https://github.com/sqlfluff/sqlfluff/pull/2376) [@tunetheweb](https://github.com/tunetheweb)
* T-SQL: Complete ASA Table Index Clause functionality [#2373](https://github.com/sqlfluff/sqlfluff/pull/2373) [@jpers36](https://github.com/jpers36)
* Add support for Jinja import and include [#2355](https://github.com/sqlfluff/sqlfluff/pull/2355) [@barrywhart](https://github.com/barrywhart)
* Add Redshift INTERVAL datatype support [#2366](https://github.com/sqlfluff/sqlfluff/pull/2366) [@rpr-ableton](https://github.com/rpr-ableton)
* Whitespace concatenated string literals for MySQL, Postgres and Redshift [#2356](https://github.com/sqlfluff/sqlfluff/pull/2356) [@jpy-git](https://github.com/jpy-git)
* Fix L026 false positive on "SELECT INTO" statement [#2371](https://github.com/sqlfluff/sqlfluff/pull/2371) [@barrywhart](https://github.com/barrywhart)
* Exclude EMIT clauses from rule L013 [#2364](https://github.com/sqlfluff/sqlfluff/pull/2364) [@tunetheweb](https://github.com/tunetheweb)
* Functional API: Segments.recursive_crawl [#2369](https://github.com/sqlfluff/sqlfluff/pull/2369) [@jpy-git](https://github.com/jpy-git)
* Complete Redshift CREATE EXTERNAL TABLE support [#2354](https://github.com/sqlfluff/sqlfluff/pull/2354) [@rpr-ableton](https://github.com/rpr-ableton)
* L041: Fix duplicate DISTINCT corruption [#2365](https://github.com/sqlfluff/sqlfluff/pull/2365) [@jpy-git](https://github.com/jpy-git)
* Bigquery Create View with Options [#2359](https://github.com/sqlfluff/sqlfluff/pull/2359) [@tunetheweb](https://github.com/tunetheweb)
* L026: Handle DML statements and multiple levels of nesting [#2336](https://github.com/sqlfluff/sqlfluff/pull/2336) [@barrywhart](https://github.com/barrywhart)
* Postgres & MySQL: cleanup AliasExpressionSegment [#2353](https://github.com/sqlfluff/sqlfluff/pull/2353) [@jpy-git](https://github.com/jpy-git)
* Redefine MySQL Interval segment [#2351](https://github.com/sqlfluff/sqlfluff/pull/2351) [@rpr-ableton](https://github.com/rpr-ableton)
* Postgres: INSERT INTO table alias [#2349](https://github.com/sqlfluff/sqlfluff/pull/2349) [@jpy-git](https://github.com/jpy-git)
* L043: Remove redundant CASE statement replacing NULLS with NULLS [#2346](https://github.com/sqlfluff/sqlfluff/pull/2346) [@jpy-git](https://github.com/jpy-git)
* Add RedShift DATASHARE support [#2350](https://github.com/sqlfluff/sqlfluff/pull/2350) [@rpr-ableton](https://github.com/rpr-ableton)
* Various documentation updates [#2347](https://github.com/sqlfluff/sqlfluff/pull/2347) [@tunetheweb](https://github.com/tunetheweb)
* Snowflake ALTER TABLE: Drop multiple columns [#2348](https://github.com/sqlfluff/sqlfluff/pull/2348) [@jpy-git](https://github.com/jpy-git)
* Configuration doc: add rule configuration section [#2291](https://github.com/sqlfluff/sqlfluff/pull/2291) [@juhoautio](https://github.com/juhoautio)
* Redshift: create model, show model & data types  [#2338](https://github.com/sqlfluff/sqlfluff/pull/2338) [@rpr-ableton](https://github.com/rpr-ableton)
* L059: Unnecessary quoted identifier [#2341](https://github.com/sqlfluff/sqlfluff/pull/2341) [@jpy-git](https://github.com/jpy-git)
* L043: Use simple replace to apply fixes [#2343](https://github.com/sqlfluff/sqlfluff/pull/2343) [@jpy-git](https://github.com/jpy-git)
* T-SQL: Add functionality to PARTITION BY clause [#2335](https://github.com/sqlfluff/sqlfluff/pull/2335) [@jpers36](https://github.com/jpers36)
* L039 casting operator postgres fix [#2334](https://github.com/sqlfluff/sqlfluff/pull/2334) [@jpy-git](https://github.com/jpy-git)
* `AnySetOf` grammar [#2326](https://github.com/sqlfluff/sqlfluff/pull/2326) [@jpy-git](https://github.com/jpy-git)
* Redshift: update CREATE TABLE AS match_grammar [#2333](https://github.com/sqlfluff/sqlfluff/pull/2333) [@rpr-ableton](https://github.com/rpr-ableton)
* Redshift CREATE EXTERNAL TABLE: TABLE PROPERTIES [#2330](https://github.com/sqlfluff/sqlfluff/pull/2330) [@jpy-git](https://github.com/jpy-git)
* Snowflake: Flush out `ALTER TABLE`'s `tableColumnAction` grammar [#2332](https://github.com/sqlfluff/sqlfluff/pull/2332) [@wong-codaio](https://github.com/wong-codaio)
* Snowflake ALTER TABLE: Add clusteringAction [#2329](https://github.com/sqlfluff/sqlfluff/pull/2329) [@jpy-git](https://github.com/jpy-git)
* Snowflake ALTER TABLE: Add searchOptimizationAction [#2328](https://github.com/sqlfluff/sqlfluff/pull/2328) [@jpy-git](https://github.com/jpy-git)
* Fix numeric literal grammar for Postgres/MySQL/Exasol [#2324](https://github.com/sqlfluff/sqlfluff/pull/2324) [@jpy-git](https://github.com/jpy-git)
* L039: Remove spaces between comparison operators (T-SQL) [#2325](https://github.com/sqlfluff/sqlfluff/pull/2325) [@jpy-git](https://github.com/jpy-git)
* Enable setting a target of a dbt profile [#2236](https://github.com/sqlfluff/sqlfluff/pull/2236) [@yu-iskw](https://github.com/yu-iskw)
* Snowflake: Add support for column rename [#2327](https://github.com/sqlfluff/sqlfluff/pull/2327) [@wong-codaio](https://github.com/wong-codaio)
* Snowflake: Added `AlterTableStatement` specific for Snowflake [#2267](https://github.com/sqlfluff/sqlfluff/pull/2267) [@wong-codaio](https://github.com/wong-codaio)
* Full REFERENCES grammar for CREATE TABLE statement [#2315](https://github.com/sqlfluff/sqlfluff/pull/2315) [@jpy-git](https://github.com/jpy-git)
* Fix Spark numeric literals [#2317](https://github.com/sqlfluff/sqlfluff/pull/2317) [@jpy-git](https://github.com/jpy-git)
* Change type of Snowflake stage paths to fix issues with L044 [#2320](https://github.com/sqlfluff/sqlfluff/pull/2320) [@chwiese](https://github.com/chwiese)
* Add Bytes Quoted Literals to Spark dialect [#2312](https://github.com/sqlfluff/sqlfluff/pull/2312) [@jpy-git](https://github.com/jpy-git)
* Fix L044 assertion failure with delete stmt & cte [#2321](https://github.com/sqlfluff/sqlfluff/pull/2321) [@barrywhart](https://github.com/barrywhart)
* L003 should consider only *literal* leading whitespace (ignore templated) [#2304](https://github.com/sqlfluff/sqlfluff/pull/2304) [@barrywhart](https://github.com/barrywhart)
* Redshift: update reserved keywords [#2318](https://github.com/sqlfluff/sqlfluff/pull/2318) [@rpr-ableton](https://github.com/rpr-ableton)
* docs: Document how to run SQLFluff with local changes to test them [#2316](https://github.com/sqlfluff/sqlfluff/pull/2316) [@kayman-mk](https://github.com/kayman-mk)
* Update redshift unreserved keywords [#2310](https://github.com/sqlfluff/sqlfluff/pull/2310) [@jpy-git](https://github.com/jpy-git)
* Fix spark and hive quoted literals [#2311](https://github.com/sqlfluff/sqlfluff/pull/2311) [@jpy-git](https://github.com/jpy-git)
* Oracle Dialect [#2293](https://github.com/sqlfluff/sqlfluff/pull/2293) [@r0fls](https://github.com/r0fls)
* Redshift dialect: add COPY and UNLOAD statements [#2307](https://github.com/sqlfluff/sqlfluff/pull/2307) [@rpr-ableton](https://github.com/rpr-ableton)
* L052: Fix case where no preceding segments and mulitline [#2279](https://github.com/sqlfluff/sqlfluff/pull/2279) [@jpy-git](https://github.com/jpy-git)
* Update rule L049 to handle EXEC assignments [#2308](https://github.com/sqlfluff/sqlfluff/pull/2308) [@tunetheweb](https://github.com/tunetheweb)
* Remove DATE, DATETIME and TIME from BigQuery DatePart [#2283](https://github.com/sqlfluff/sqlfluff/pull/2283) [@tunetheweb](https://github.com/tunetheweb)
* Fix #1292: nocolor and verbose can work in config files [#2300](https://github.com/sqlfluff/sqlfluff/pull/2300) [@cympfh](https://github.com/cympfh)
* Allow pyproject.toml as extra_config_path [#2305](https://github.com/sqlfluff/sqlfluff/pull/2305) [@jpy-git](https://github.com/jpy-git)
* L009: Handle adding newline after trailing templated code [#2298](https://github.com/sqlfluff/sqlfluff/pull/2298) [@barrywhart](https://github.com/barrywhart)
* added missing "t" in doc for Rule_L020 [#2294](https://github.com/sqlfluff/sqlfluff/pull/2294) [@Xilorole](https://github.com/Xilorole)
* docs: Document configuration keyword for rule L054 [#2288](https://github.com/sqlfluff/sqlfluff/pull/2288) [@tomasfarias](https://github.com/tomasfarias)
* Update L009 to operate in raw, not templated space [#2285](https://github.com/sqlfluff/sqlfluff/pull/2285) [@barrywhart](https://github.com/barrywhart)
* Redshift CREATE LIBRARY statements [#2277](https://github.com/sqlfluff/sqlfluff/pull/2277) [@rpr-ableton](https://github.com/rpr-ableton)
* L025 with 'bigquery' dialect: Correctly interpret calling functions with a table as a parameter [#2278](https://github.com/sqlfluff/sqlfluff/pull/2278) [@barrywhart](https://github.com/barrywhart)
* Spark3: Coverage for `REFRESH` auxiliary statements [#2282](https://github.com/sqlfluff/sqlfluff/pull/2282) [@R7L208](https://github.com/R7L208)
* Spark3: Coverage for `USE DATABASE` statement. [#2276](https://github.com/sqlfluff/sqlfluff/pull/2276) [@R7L208](https://github.com/R7L208)
* Fix link for editing 'In The Wild' page with new base branch, `main` [#2280](https://github.com/sqlfluff/sqlfluff/pull/2280) [@barnett](https://github.com/barnett)
* Optionally allow additional configurable characters in L057 [#2274](https://github.com/sqlfluff/sqlfluff/pull/2274) [@tunetheweb](https://github.com/tunetheweb)
* L025 should look at subqueries [#2273](https://github.com/sqlfluff/sqlfluff/pull/2273) [@barrywhart](https://github.com/barrywhart)
* Add coverage for `TRUNCATE` statement in Spark3 dialect [#2272](https://github.com/sqlfluff/sqlfluff/pull/2272) [@R7L208](https://github.com/R7L208)
* Upgrade `click` version to 8.0+ to support `click.shell_completion` [#2271](https://github.com/sqlfluff/sqlfluff/pull/2271) [@wong-codaio](https://github.com/wong-codaio)
* Improve release checklist to make releases easier [#2263](https://github.com/sqlfluff/sqlfluff/pull/2263) [@tunetheweb](https://github.com/tunetheweb)

## New Contributors
* [@barnett](https://github.com/barnett) made their first contribution in [#2280](https://github.com/sqlfluff/sqlfluff/pull/2280)
* [@tomasfarias](https://github.com/tomasfarias) made their first contribution in [#2288](https://github.com/sqlfluff/sqlfluff/pull/2288)
* [@Xilorole](https://github.com/Xilorole) made their first contribution in [#2294](https://github.com/sqlfluff/sqlfluff/pull/2294)
* [@cympfh](https://github.com/cympfh) made their first contribution in [#2300](https://github.com/sqlfluff/sqlfluff/pull/2300)
* [@r0fls](https://github.com/r0fls) made their first contribution in [#2293](https://github.com/sqlfluff/sqlfluff/pull/2293)
* [@yu-iskw](https://github.com/yu-iskw) made their first contribution in [#2236](https://github.com/sqlfluff/sqlfluff/pull/2236)
* [@fdw](https://github.com/fdw) made their first contribution in [#2399](https://github.com/sqlfluff/sqlfluff/pull/2399)


## [0.9.1] - 2022-01-08

## Highlights
* Fix dbt 1.0.0 connection issue
* Fix some SQL corruption issues with templated code
* New components to simplify creating rules
* Remove support for Python 3.6

## What’s Changed
* Fix delimited identifier parsing for spark3 [#2111](https://github.com/sqlfluff/sqlfluff/pull/2111) [@mcannamela](https://github.com/mcannamela)
* Stop numeric literal from splitting valid naked identifiers. [#2114](https://github.com/sqlfluff/sqlfluff/pull/2114) [@jpy-git](https://github.com/jpy-git)
* Grammar: Add CREATE USER/GROUP statement to Redshift dialect [#2115](https://github.com/sqlfluff/sqlfluff/pull/2115) [@jpy-git](https://github.com/jpy-git)
* Fix mypy type raise in L003 [#2127](https://github.com/sqlfluff/sqlfluff/pull/2127) [@barrywhart](https://github.com/barrywhart)
* Add ability to parse multiple GO/semicolon delimiters [#2124](https://github.com/sqlfluff/sqlfluff/pull/2124) [@jpy-git](https://github.com/jpy-git)
* Allowed array/struct values in `default` definition of `declare` [#2120](https://github.com/sqlfluff/sqlfluff/pull/2120) [@KulykDmytro](https://github.com/KulykDmytro)
* Normalise input newlines [#2128](https://github.com/sqlfluff/sqlfluff/pull/2128) [@jpy-git](https://github.com/jpy-git)
* Clean up all files using the pre-commit hook [#2123](https://github.com/sqlfluff/sqlfluff/pull/2123) [@kayman-mk](https://github.com/kayman-mk)
* Refined LintFix API [#2133](https://github.com/sqlfluff/sqlfluff/pull/2133) [@jpy-git](https://github.com/jpy-git)
* Hotfix for LintFix comparisons [#2138](https://github.com/sqlfluff/sqlfluff/pull/2138) [@jpy-git](https://github.com/jpy-git)
* Lint spaces in qualified names [#2130](https://github.com/sqlfluff/sqlfluff/pull/2130) [@jpers36](https://github.com/jpers36)
* Remove support for Python 3.6 (it's "end of life" December 23, 2021) [#2141](https://github.com/sqlfluff/sqlfluff/pull/2141) [@barrywhart](https://github.com/barrywhart)
* Fully remove python3.6 references [#2142](https://github.com/sqlfluff/sqlfluff/pull/2142) [@jpy-git](https://github.com/jpy-git)
* Fix L022 to not flag CTE column definitions [#2139](https://github.com/sqlfluff/sqlfluff/pull/2139) [@jpy-git](https://github.com/jpy-git)
* docs: set `dbt_modules` to `dbt_packages` [#2143](https://github.com/sqlfluff/sqlfluff/pull/2143) [@ciklista](https://github.com/ciklista)
* Hive: add INTERVAL syntax [#2144](https://github.com/sqlfluff/sqlfluff/pull/2144) [@juhoautio](https://github.com/juhoautio)
* Fix mypy error on python 3.7 [#2147](https://github.com/sqlfluff/sqlfluff/pull/2147) [@juhoautio](https://github.com/juhoautio)
* Update PR template to reference tox generate-fixture-yml command [#2148](https://github.com/sqlfluff/sqlfluff/pull/2148) [@jpy-git](https://github.com/jpy-git)
* Update index.rst notable changes with 0.9.0 details [#2132](https://github.com/sqlfluff/sqlfluff/pull/2132) [@jpy-git](https://github.com/jpy-git)
* Add ALTER USER and ALTER GROUP to redshift dialect [#2131](https://github.com/sqlfluff/sqlfluff/pull/2131) [@jpy-git](https://github.com/jpy-git)
* Add complete DESCRIBE grammar to Snowflake dialect [#2149](https://github.com/sqlfluff/sqlfluff/pull/2149) [@jpy-git](https://github.com/jpy-git)
* Fix bug with BigQuery UNPIVOT [#2156](https://github.com/sqlfluff/sqlfluff/pull/2156) [@tunetheweb](https://github.com/tunetheweb)
* Make L057 compatible with BigQuery [#2151](https://github.com/sqlfluff/sqlfluff/pull/2151) [@tunetheweb](https://github.com/tunetheweb)
* T-SQL: Proper Indentation of ELSE IF [#2157](https://github.com/sqlfluff/sqlfluff/pull/2157) [@jpers36](https://github.com/jpers36)
* Linter Test Name Duplication [#2158](https://github.com/sqlfluff/sqlfluff/pull/2158) [@jpers36](https://github.com/jpers36)
* Add struct support for `hive` and `redshift` (L026, L028) [#2154](https://github.com/sqlfluff/sqlfluff/pull/2154) [@KulykDmytro](https://github.com/KulykDmytro)
* Postgres - Support functions prepended with _ and containing $ [#2159](https://github.com/sqlfluff/sqlfluff/pull/2159) [@jpy-git](https://github.com/jpy-git)
* T-SQL: function parsing/linting [#2155](https://github.com/sqlfluff/sqlfluff/pull/2155) [@jpers36](https://github.com/jpers36)
* T-SQL: Add THROW statement [#2163](https://github.com/sqlfluff/sqlfluff/pull/2163) [@jpers36](https://github.com/jpers36)
* Add yamllint to project [#2162](https://github.com/sqlfluff/sqlfluff/pull/2162) [@tunetheweb](https://github.com/tunetheweb)
* Fix outdated docstring in dialects_test [#2166](https://github.com/sqlfluff/sqlfluff/pull/2166) [@juhoautio](https://github.com/juhoautio)
* Minor comment fixes [#2179](https://github.com/sqlfluff/sqlfluff/pull/2179) [@juhoautio](https://github.com/juhoautio)
* L010 to apply to date_part (capitalization policy for time units) [#2167](https://github.com/sqlfluff/sqlfluff/pull/2167) [@juhoautio](https://github.com/juhoautio)
* ALTER GROUP fix to accommodate quoted objects [#2188](https://github.com/sqlfluff/sqlfluff/pull/2188) [@tdstark](https://github.com/tdstark)
* Lexer: add non-breaking spaces to whitespace [#2189](https://github.com/sqlfluff/sqlfluff/pull/2189) [@jpers36](https://github.com/jpers36)
* Grammar: Add COMMENT statement to Snowflake [#2173](https://github.com/sqlfluff/sqlfluff/pull/2173) [@jpy-git](https://github.com/jpy-git)
* Grammar: Add DISCARD statement to Postgres dialect [#2175](https://github.com/sqlfluff/sqlfluff/pull/2175) [@jpy-git](https://github.com/jpy-git)
* Grammar: Add UNDROP statement to Snowflake dialect [#2177](https://github.com/sqlfluff/sqlfluff/pull/2177) [@jpy-git](https://github.com/jpy-git)
* Grammar: Add UNSET statement to Snowflake dialect [#2181](https://github.com/sqlfluff/sqlfluff/pull/2181) [@jpy-git](https://github.com/jpy-git)
* Grammar: Add RESET statement to Postgres dialect [#2182](https://github.com/sqlfluff/sqlfluff/pull/2182) [@jpy-git](https://github.com/jpy-git)
* Grammar: Add LOAD statement to Postgres dialect [#2183](https://github.com/sqlfluff/sqlfluff/pull/2183) [@jpy-git](https://github.com/jpy-git)
* Grammar: Fix TRUNCATE statement in Snowflake dialect [#2184](https://github.com/sqlfluff/sqlfluff/pull/2184) [@jpy-git](https://github.com/jpy-git)
* Grammar: Add HELP statement to MySQL dialect [#2191](https://github.com/sqlfluff/sqlfluff/pull/2191) [@jpy-git](https://github.com/jpy-git)
* Grammar: Add PURGE BINARY LOGS statement to MySQL dialect [#2193](https://github.com/sqlfluff/sqlfluff/pull/2193) [@jpy-git](https://github.com/jpy-git)
* Grammar: Add RESET MASTER statement to MySQL dialect [#2194](https://github.com/sqlfluff/sqlfluff/pull/2194) [@jpy-git](https://github.com/jpy-git)
* Grammar: Add RENAME TABLE statement to MySQL dialect [#2195](https://github.com/sqlfluff/sqlfluff/pull/2195) [@jpy-git](https://github.com/jpy-git)
* Grammar: Tidy up transaction statements in Snowflake dialect [#2196](https://github.com/sqlfluff/sqlfluff/pull/2196) [@jpy-git](https://github.com/jpy-git)
* Modifying Redshift USER/GROUP Statements To Use `ObjectReferenceSegment` [#2190](https://github.com/sqlfluff/sqlfluff/pull/2190) [@tdstark](https://github.com/tdstark)
* Grammar: Fix TRUNCATE statement in Postgres dialect [#2185](https://github.com/sqlfluff/sqlfluff/pull/2185) [@jpy-git](https://github.com/jpy-git)
* Grammar: Add LISTEN, NOTIFY, and UNLISTEN statements to Postgres dialect [#2174](https://github.com/sqlfluff/sqlfluff/pull/2174) [@jpy-git](https://github.com/jpy-git)
* Grammar: Tidy up Snowflake/MySQL/HIVE USE statements [#2187](https://github.com/sqlfluff/sqlfluff/pull/2187) [@jpy-git](https://github.com/jpy-git)
* Make Snowflake keywords unreserved: account, organization, pivot [#2172](https://github.com/sqlfluff/sqlfluff/pull/2172) [@jpy-git](https://github.com/jpy-git)
* Grammar: Add SET sql_log_bin statement to MySQL dialect [#2192](https://github.com/sqlfluff/sqlfluff/pull/2192) [@jpy-git](https://github.com/jpy-git)
* Grammar: Add CALL statement to Snowflake dialect [#2176](https://github.com/sqlfluff/sqlfluff/pull/2176) [@jpy-git](https://github.com/jpy-git)
* L027 Fix self referring column alias edge case [#2171](https://github.com/sqlfluff/sqlfluff/pull/2171) [@jpy-git](https://github.com/jpy-git)
* T-SQL: Remove dependency on ANSI keyword lists [#2170](https://github.com/sqlfluff/sqlfluff/pull/2170) [@jpers36](https://github.com/jpers36)
* Grammar: Add Table Maintenance Statements to MySQL dialect [#2198](https://github.com/sqlfluff/sqlfluff/pull/2198) [@jpy-git](https://github.com/jpy-git)
* Adding CREATE TABLE AS to Redshift [#2205](https://github.com/sqlfluff/sqlfluff/pull/2205) [@tdstark](https://github.com/tdstark)
* T-SQL: Add support for ALTER TABLE ALTER COLUMN [#2208](https://github.com/sqlfluff/sqlfluff/pull/2208) [@jpers36](https://github.com/jpers36)
* Remove oyaml in favour of pyyaml [#2210](https://github.com/sqlfluff/sqlfluff/pull/2210) [@jpy-git](https://github.com/jpy-git)
* Support Spark `CREATE TABLE LIKE` syntax [#2207](https://github.com/sqlfluff/sqlfluff/pull/2207) [@R7L208](https://github.com/R7L208)
* Add override for linguist to include SQL in language statistics [#2214](https://github.com/sqlfluff/sqlfluff/pull/2214) [@jpy-git](https://github.com/jpy-git)
* Add type stubs for appdirs and colorama to improve mypy coverage [#2211](https://github.com/sqlfluff/sqlfluff/pull/2211) [@jpy-git](https://github.com/jpy-git)
* Remove cached-property in favour of stdlib functools implementation [#2212](https://github.com/sqlfluff/sqlfluff/pull/2212) [@jpy-git](https://github.com/jpy-git)
* Restructure CASE segment (extract WHEN and ELSE into their own segment types) [#2213](https://github.com/sqlfluff/sqlfluff/pull/2213) [@barrywhart](https://github.com/barrywhart)
* Add types-regex package for type checking [#2216](https://github.com/sqlfluff/sqlfluff/pull/2216) [@jpy-git](https://github.com/jpy-git)
* Snowflake: Split out `CREATE VIEW` into its own segment [#2217](https://github.com/sqlfluff/sqlfluff/pull/2217) [@wong-codaio](https://github.com/wong-codaio)
* Grammar: Fix multi-character comparison operators [#2197](https://github.com/sqlfluff/sqlfluff/pull/2197) [@jpy-git](https://github.com/jpy-git)
* Snowflake: Support TOP N select clause modifier [#2222](https://github.com/sqlfluff/sqlfluff/pull/2222) [@wong-codaio](https://github.com/wong-codaio)
* Fix CLI arguments to allow for autocompletion [#2218](https://github.com/sqlfluff/sqlfluff/pull/2218) [@jpy-git](https://github.com/jpy-git)
* Simplify rule creation by adding a functional API to RuleContext [#2126](https://github.com/sqlfluff/sqlfluff/pull/2126) [@barrywhart](https://github.com/barrywhart)
* Simplify nested cases [#2223](https://github.com/sqlfluff/sqlfluff/pull/2223) [@barrywhart](https://github.com/barrywhart)
* Reword lint message for L058 per review [#2226](https://github.com/sqlfluff/sqlfluff/pull/2226) [@barrywhart](https://github.com/barrywhart)
* Update BaseRule.discard_unsafe_fixes() to avoid touching templated code [#2220](https://github.com/sqlfluff/sqlfluff/pull/2220) [@barrywhart](https://github.com/barrywhart)
* Add L059 - Capitalization on Data Types [#2227](https://github.com/sqlfluff/sqlfluff/pull/2227) [@tdstark](https://github.com/tdstark)
* T-SQL: Table valued functions [#2233](https://github.com/sqlfluff/sqlfluff/pull/2233) [@jpers36](https://github.com/jpers36)
* Don't allow fixes to COPY code from templated regions [#2231](https://github.com/sqlfluff/sqlfluff/pull/2231) [@barrywhart](https://github.com/barrywhart)
* Fix several small issues with rule docs [#2234](https://github.com/sqlfluff/sqlfluff/pull/2234) [@barrywhart](https://github.com/barrywhart)
* postgres: Add datatypes [#2121](https://github.com/sqlfluff/sqlfluff/pull/2121) [@kayman-mk](https://github.com/kayman-mk)
* Combine L059 and L010 [#2238](https://github.com/sqlfluff/sqlfluff/pull/2238) [@tdstark](https://github.com/tdstark)
* Fix L044 assertion failure: "SELECT *" with no "FROM" clause [#2239](https://github.com/sqlfluff/sqlfluff/pull/2239) [@barrywhart](https://github.com/barrywhart)
* Docs: Make Specific Rules docstring more user friendly [#2241](https://github.com/sqlfluff/sqlfluff/pull/2241) [@jpy-git](https://github.com/jpy-git)
* Fix a bug handling Jinja "{% set %}" blocks with a templated block inside [#2240](https://github.com/sqlfluff/sqlfluff/pull/2240) [@barrywhart](https://github.com/barrywhart)
* Redshift lint create external table statements [#2229](https://github.com/sqlfluff/sqlfluff/pull/2229) [@tinder-albertyue](https://github.com/tinder-albertyue)
* Update tox.ini for best practices [#2243](https://github.com/sqlfluff/sqlfluff/pull/2243) [@jpy-git](https://github.com/jpy-git)
* Docs: Make code blocks consistent [#2242](https://github.com/sqlfluff/sqlfluff/pull/2242) [@jpy-git](https://github.com/jpy-git)
* Add support for nested Jinja macros [#2246](https://github.com/sqlfluff/sqlfluff/pull/2246) [@barrywhart](https://github.com/barrywhart)
* Support `DROP` DDL statements for Spark3 [#2215](https://github.com/sqlfluff/sqlfluff/pull/2215) [@R7L208](https://github.com/R7L208)
* Docker Compose environment for SQLFluff developers [#2254](https://github.com/sqlfluff/sqlfluff/pull/2254) [@barrywhart](https://github.com/barrywhart)
* T-SQL: Add OFFSET unreserved keyword [#2258](https://github.com/sqlfluff/sqlfluff/pull/2258) [@jpers36](https://github.com/jpers36)
* Fix connection issue in dbt 1.0.0 [#2230](https://github.com/sqlfluff/sqlfluff/pull/2230) [@NiallRees](https://github.com/NiallRees)
* Redshift CREATE SCHEMA statements [#2252](https://github.com/sqlfluff/sqlfluff/pull/2252) [@rpr-ableton](https://github.com/rpr-ableton)
* Enhance Snowflake COPY INTO [#2250](https://github.com/sqlfluff/sqlfluff/pull/2250) [@chwiese](https://github.com/chwiese)
* Coverage for 'REPAIR' Statements for Hive & Spark3 dialect [#2256](https://github.com/sqlfluff/sqlfluff/pull/2256) [@R7L208](https://github.com/R7L208)

## New Contributors
* [@mcannamela](https://github.com/mcannamela) made their first contribution in [#2111](https://github.com/sqlfluff/sqlfluff/pull/2111)
* [@ciklista](https://github.com/ciklista) made their first contribution in [#2143](https://github.com/sqlfluff/sqlfluff/pull/2143)
* [@juhoautio](https://github.com/juhoautio) made their first contribution in [#2144](https://github.com/sqlfluff/sqlfluff/pull/2144)
* [@tinder-albertyue](https://github.com/tinder-albertyue) made their first contribution in [#2229](https://github.com/sqlfluff/sqlfluff/pull/2229)
* [@rpr-ableton](https://github.com/rpr-ableton) made their first contribution in [#2252](https://github.com/sqlfluff/sqlfluff/pull/2252)

## [0.9.0] - 2021-12-13

## What’s Changed

This release brings about several great new additions including:
- dbt 1.0.0 compatibility.
- CLI and Simple API parameters to provide custom paths to config files.
- Refinement to Simple API to return parse output in JSON format rather than as an internal SQLFluff object (**BREAKING CHANGE**).
- An [Official SQLFluff Docker Image](https://hub.docker.com/r/sqlfluff/sqlfluff).
- Grammar improvements across various dialects.
- A new rule (L057) to check for non-alphanumeric values in identifiers.

There have also been many bug fixes and improvements to the CI and development processes.

## 🚀 Enhancements

* T-SQL: Reserved Keyword cleanup [#2100](https://github.com/sqlfluff/sqlfluff/pull/2100) [@jpers36](https://github.com/jpers36)
* Add wiki links to CONTRIBUTING.md [#2106](https://github.com/sqlfluff/sqlfluff/pull/2106) [@tunetheweb](https://github.com/tunetheweb)
* Add snowflake create stage and alter stage statements + RegexParser case fix [#2098](https://github.com/sqlfluff/sqlfluff/pull/2098) [@chwiese](https://github.com/chwiese)
* Allow for more value types in ALTER TABLE ALTER COLUMN SET DEFAULT statement [#2101](https://github.com/sqlfluff/sqlfluff/pull/2101) [@derickl](https://github.com/derickl)
* Grammar: Adds support for ALTER VIEW statement for Postgres dialect [#2096](https://github.com/sqlfluff/sqlfluff/pull/2096) [@derickl](https://github.com/derickl)
* Add example for using JSON output of Simple API parse function [#2099](https://github.com/sqlfluff/sqlfluff/pull/2099) [@jpy-git](https://github.com/jpy-git)
* Allow optional keywords in create table unique constraints [#2077](https://github.com/sqlfluff/sqlfluff/pull/2077) [@kayman-mk](https://github.com/kayman-mk)
* Grammar: Adds support for ALTER FUNCTION statement for Postgres dialect [#2090](https://github.com/sqlfluff/sqlfluff/pull/2090) [@derickl](https://github.com/derickl)
* Grammar: adds support for CREATE/ALTER/DROP DATABASE for Postgres dialect [#2081](https://github.com/sqlfluff/sqlfluff/pull/2081) [@derickl](https://github.com/derickl)
* Update parse method of Simple API to output JSON parse tree [#2082](https://github.com/sqlfluff/sqlfluff/pull/2082) [@jpy-git](https://github.com/jpy-git)
* T-SQL dialect: add parsing for MERGE statement [#2057](https://github.com/sqlfluff/sqlfluff/pull/2057) [@tkachenkomaria244](https://github.com/tkachenkomaria244)
* Simple API config path [#2080](https://github.com/sqlfluff/sqlfluff/pull/2080) [@jpy-git](https://github.com/jpy-git)
* dbt 1.0.0 compatibility [#2079](https://github.com/sqlfluff/sqlfluff/pull/2079) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Parse `on delete` and `on update` clause for create table constraints [#2076](https://github.com/sqlfluff/sqlfluff/pull/2076) [@kayman-mk](https://github.com/kayman-mk)
* Pre-commit: Add hook for doc8 [#2074](https://github.com/sqlfluff/sqlfluff/pull/2074) [@jpy-git](https://github.com/jpy-git)
* Grammar: Fix typo in Alter Table parser in Postgres dialect [#2072](https://github.com/sqlfluff/sqlfluff/pull/2072) [@derickl](https://github.com/derickl)
* Grammar: Adds support for materialized views for postgres dialect [#2041](https://github.com/sqlfluff/sqlfluff/pull/2041) [@derickl](https://github.com/derickl)
* Add basic pre-commit config [#2067](https://github.com/sqlfluff/sqlfluff/pull/2067) [@jpy-git](https://github.com/jpy-git)
* CLI: Add --ignore-local-config flag [#2061](https://github.com/sqlfluff/sqlfluff/pull/2061) [@jpy-git](https://github.com/jpy-git)
* T-SQL: INSERT INTO [#2054](https://github.com/sqlfluff/sqlfluff/pull/2054) [@jpers36](https://github.com/jpers36)
* Add --disable-noqa option to CLI and config [#2043](https://github.com/sqlfluff/sqlfluff/pull/2043) [@jpy-git](https://github.com/jpy-git)
* T-SQL: TRY/CATCH [#2044](https://github.com/sqlfluff/sqlfluff/pull/2044) [@jpers36](https://github.com/jpers36)
* enabled arrays support in `declare` and `set` statements for `bigquery` dialect [#2038](https://github.com/sqlfluff/sqlfluff/pull/2038) [@KulykDmytro](https://github.com/KulykDmytro)
* L008 refactor [#2004](https://github.com/sqlfluff/sqlfluff/pull/2004) [@jpy-git](https://github.com/jpy-git)
* Support __init__.py for library_path [#1976](https://github.com/sqlfluff/sqlfluff/pull/1976) [@Tonkonozhenko](https://github.com/Tonkonozhenko)
* L052: Redefine semi-colon newline to multiline newline [#2022](https://github.com/sqlfluff/sqlfluff/pull/2022) [@jpy-git](https://github.com/jpy-git)
* Grammar: Remove hash inline comment from Postgres [#2035](https://github.com/sqlfluff/sqlfluff/pull/2035) [@jpy-git](https://github.com/jpy-git)
* `noqa` enhancement: Enable glob rule matching for inline comments [#2002](https://github.com/sqlfluff/sqlfluff/pull/2002) [@jpy-git](https://github.com/jpy-git)
* T-SQL (ASA): Allow for table identifier in DELETE clause [#2031](https://github.com/sqlfluff/sqlfluff/pull/2031) [@jpers36](https://github.com/jpers36)
* T-SQL (ASA): Fix CTAS with WITH statement [#2028](https://github.com/sqlfluff/sqlfluff/pull/2028) [@jpers36](https://github.com/jpers36)
* Grammar: Parse multiple grants [#2023](https://github.com/sqlfluff/sqlfluff/pull/2023) [@jpy-git](https://github.com/jpy-git)
* Add tsql nested block comment support and add regex package dependency [#2027](https://github.com/sqlfluff/sqlfluff/pull/2027) [@jpy-git](https://github.com/jpy-git)
* Grammar: Add complete Snowflake datetime units [#2026](https://github.com/sqlfluff/sqlfluff/pull/2026) [@jpy-git](https://github.com/jpy-git)
* Grammar: Add DROP POLICY statement to postgres dialect [#2024](https://github.com/sqlfluff/sqlfluff/pull/2024) [@jpy-git](https://github.com/jpy-git)
* Grammar: Add complete datetime units to postgres dialect [#2025](https://github.com/sqlfluff/sqlfluff/pull/2025) [@jpy-git](https://github.com/jpy-git)
* Grammar: Postgres CREATE POLICY [#2021](https://github.com/sqlfluff/sqlfluff/pull/2021) [@jpy-git](https://github.com/jpy-git)
* Speed up CI [#1957](https://github.com/sqlfluff/sqlfluff/pull/1957) [@pwildenhain](https://github.com/pwildenhain)
* Add support for Snowflake create/alter SQL and js UDF [#1993](https://github.com/sqlfluff/sqlfluff/pull/1993) [@chwiese](https://github.com/chwiese)
* Add encoding CLI argument [#1994](https://github.com/sqlfluff/sqlfluff/pull/1994) [@jpy-git](https://github.com/jpy-git)
* T-SQL: Spaces allowed in comparison operators [#1965](https://github.com/sqlfluff/sqlfluff/pull/1965) [@jpers36](https://github.com/jpers36)
* Add Snowflake schema options [#1950](https://github.com/sqlfluff/sqlfluff/pull/1950) [@chwiese](https://github.com/chwiese)
* CLI/`.sqlfluff` enhancement: Rule globs [#1972](https://github.com/sqlfluff/sqlfluff/pull/1972) [@jpy-git](https://github.com/jpy-git)
* Add config CLI argument to lint, fix, and parse [#1986](https://github.com/sqlfluff/sqlfluff/pull/1986) [@jpy-git](https://github.com/jpy-git)
* Add type hints to simple API [#1951](https://github.com/sqlfluff/sqlfluff/pull/1951) [@jpy-git](https://github.com/jpy-git)
* New rule to flag special characters in identifiers [#1958](https://github.com/sqlfluff/sqlfluff/pull/1958) [@jpers36](https://github.com/jpers36)
* Allow column references in IN statement [#1971](https://github.com/sqlfluff/sqlfluff/pull/1971) [@tunetheweb](https://github.com/tunetheweb)
* Remove config.ini in favor of setup.cfg [#1966](https://github.com/sqlfluff/sqlfluff/pull/1966) [@jpy-git](https://github.com/jpy-git)
* Convert sqlfluff-templater-dbt setup.py to setup.cfg [#1963](https://github.com/sqlfluff/sqlfluff/pull/1963) [@jpy-git](https://github.com/jpy-git)
* Official Docker image: Dockerfile and Github Actions workflow [#1945](https://github.com/sqlfluff/sqlfluff/pull/1945) [@jpy-git](https://github.com/jpy-git)
* Move package metadata to setup.cfg [#1960](https://github.com/sqlfluff/sqlfluff/pull/1960) [@jpy-git](https://github.com/jpy-git)

## 🐛 Bug Fixes

* Fix tsql block comment close [#2095](https://github.com/sqlfluff/sqlfluff/pull/2095) [@jpy-git](https://github.com/jpy-git)
* Fix PlaceholderTemplater slice_type for templated code (substitutions) [#2085](https://github.com/sqlfluff/sqlfluff/pull/2085) [@barrywhart](https://github.com/barrywhart)
* Exasol: Fix UDF script syntax [#2083](https://github.com/sqlfluff/sqlfluff/pull/2083) [@sti0](https://github.com/sti0)
* Fix issues with placeholder templating docs [#2078](https://github.com/sqlfluff/sqlfluff/pull/2078) [@jpy-git](https://github.com/jpy-git)
* Update dbt templater docs to clarify that the profiles_dir setting is optional [#2070](https://github.com/sqlfluff/sqlfluff/pull/2070) [@barrywhart](https://github.com/barrywhart)
* Bug fix of L054 for Snowflake and Exasol [#2069](https://github.com/sqlfluff/sqlfluff/pull/2069) [@tunetheweb](https://github.com/tunetheweb)
* Fix L043 issue when trying to autofix functions [#2059](https://github.com/sqlfluff/sqlfluff/pull/2059) [@jpy-git](https://github.com/jpy-git)
* Add request for users dbt version in bug_report issue template [#2058](https://github.com/sqlfluff/sqlfluff/pull/2058) [@jpy-git](https://github.com/jpy-git)
* Fix parameters for Snowflake create tasks statement [#2037](https://github.com/sqlfluff/sqlfluff/pull/2037) [@chwiese](https://github.com/chwiese)
* Linguist: Include test/** in language statistics to better reflect use of SQL [#2034](https://github.com/sqlfluff/sqlfluff/pull/2034) [@jpy-git](https://github.com/jpy-git)
* L044 should handle nested CTEs [#1991](https://github.com/sqlfluff/sqlfluff/pull/1991) [@barrywhart](https://github.com/barrywhart)
* Add dbt adapter install advice to configuration documentation [#2011](https://github.com/sqlfluff/sqlfluff/pull/2011) [@jpy-git](https://github.com/jpy-git)
* Update pre-commit dbt instructions to reference separate dbt package [#2005](https://github.com/sqlfluff/sqlfluff/pull/2005) [@jpy-git](https://github.com/jpy-git)
* Fix config.get for iterable sections [#2020](https://github.com/sqlfluff/sqlfluff/pull/2020) [@jpy-git](https://github.com/jpy-git)
* Fix inline comment interactions with L052 [#2019](https://github.com/sqlfluff/sqlfluff/pull/2019) [@jpy-git](https://github.com/jpy-git)
* Make Snowflake tags DRY [#1992](https://github.com/sqlfluff/sqlfluff/pull/1992) [@chwiese](https://github.com/chwiese)
* Rename whitelist/blacklist to allowlist/denylist [#1989](https://github.com/sqlfluff/sqlfluff/pull/1989) [@jpy-git](https://github.com/jpy-git)
* Fix issue with inline ignores not respecting comment lines [#1985](https://github.com/sqlfluff/sqlfluff/pull/1985) [@jpy-git](https://github.com/jpy-git)
* Fix L009 FileSegment child + new create_before/create_after edit types [#1979](https://github.com/sqlfluff/sqlfluff/pull/1979) [@jpy-git](https://github.com/jpy-git)
* Adds extra check to L054 to avoid weird error messages [#1988](https://github.com/sqlfluff/sqlfluff/pull/1988) [@tunetheweb](https://github.com/tunetheweb)
* BigQuery: Allow keywords in column reference components [#1987](https://github.com/sqlfluff/sqlfluff/pull/1987) [@tunetheweb](https://github.com/tunetheweb)
* L027: Remove unnecessary crawl in get_select_statement_info [#1974](https://github.com/sqlfluff/sqlfluff/pull/1974) [@jpy-git](https://github.com/jpy-git)
* Add __all__ attributes to __init__.py files to resolve F401 [#1949](https://github.com/sqlfluff/sqlfluff/pull/1949) [@jpy-git](https://github.com/jpy-git)
* Fix incorrect comment on L055 [#1967](https://github.com/sqlfluff/sqlfluff/pull/1967) [@jpy-git](https://github.com/jpy-git)
* Docs: fix docker hub link to public URL [#1964](https://github.com/sqlfluff/sqlfluff/pull/1964) [@kevinmarsh](https://github.com/kevinmarsh)
* Fix issue releasing dbt package: tox commands run relative to repo root [#1962](https://github.com/sqlfluff/sqlfluff/pull/1962) [@jpy-git](https://github.com/jpy-git)

## [0.8.2] - 2021-11-22

## What’s Changed

One of the biggest new features in this release is the support for SQLAlchemy and other "placeholder" templating within SQL queries. Check out [the documentation on how to set it up](https://docs.sqlfluff.com/en/latest/configuration.html#placeholder-templating).

This release also adds **seven** new rules. Get some help with your leading whitespace, semi-colon placement, inconsistent column references in `GROUP BY/ORDER BY`, and getting rid of `RIGHT JOIN`'s among other useful lints with our new rules! See our [rules documentation](https://docs.sqlfluff.com/en/stable/rules.html) for more details.

On top of those, we have made loads of grammar improvements across many dialects, improvements to the dbt templater (including issues where `sqlfluff fix` would corrupt the code :scream:), more fix routines, and lots more improvements.

## 🚀 Enhancements

* [many dialects] Implement generic placeholder templating [#1887](https://github.com/sqlfluff/sqlfluff/pull/1887) [@jacopofar](https://github.com/jacopofar)
* [many dialects] Add support for SQLAlchemy templating [#1878](https://github.com/sqlfluff/sqlfluff/pull/1878) [@jacopofar](https://github.com/jacopofar)
* Add DROP PROCEDURE statement to T-SQL [#1921](https://github.com/sqlfluff/sqlfluff/pull/1921) [@jpy-git](https://github.com/jpy-git)
* T-SQL dialect: fix index/tables creation options [#1955](https://github.com/sqlfluff/sqlfluff/pull/1955) [@tkachenkomaria244](https://github.com/tkachenkomaria244)
* Add DROP TYPE statement to ANSI dialect [#1919](https://github.com/sqlfluff/sqlfluff/pull/1919) [@jpy-git](https://github.com/jpy-git)
* Add INSERT INTO statements to Redshift Dialect [#1896](https://github.com/sqlfluff/sqlfluff/pull/1896) [@tdstark](https://github.com/tdstark)
* Added TABLESAMPLE support to Bigquery [#1897](https://github.com/sqlfluff/sqlfluff/pull/1897) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Add [LEFT] ANTI and [LEFT] SEMI joins to the Spark3 dialect [#1942](https://github.com/sqlfluff/sqlfluff/pull/1942) [@jpy-git](https://github.com/jpy-git)
* Parse UPDATE/INSERT within WITH clause [#1889](https://github.com/sqlfluff/sqlfluff/pull/1889) [@jpy-git](https://github.com/jpy-git)
* Add OVERRIDING SYSTEM/USER VALUE to insert statement in postgres dialect [#1869](https://github.com/sqlfluff/sqlfluff/pull/1869) [@jpy-git](https://github.com/jpy-git)
* Add support for DROP SCHEMA [IF EXISTS] name [ CASCADE | RESTRICT ] [#1865](https://github.com/sqlfluff/sqlfluff/pull/1865) [@gimmyxd](https://github.com/gimmyxd)
* Add CREATE TABLE Statement To Redshift [#1855](https://github.com/sqlfluff/sqlfluff/pull/1855) [@tdstark](https://github.com/tdstark)
* Add DROP TYPE statement in postgres dialect [#1870](https://github.com/sqlfluff/sqlfluff/pull/1870) [@jpy-git](https://github.com/jpy-git)
* Add SEQUENCE NAME to postgres sequence options [#1866](https://github.com/sqlfluff/sqlfluff/pull/1866) [@jpy-git](https://github.com/jpy-git)
* Added SET Statement to Postgres [#1877](https://github.com/sqlfluff/sqlfluff/pull/1877) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: Allow use of quoted identifiers to ALTER TABLE OWNER TO [#1856](https://github.com/sqlfluff/sqlfluff/pull/1856) [@markpolyak](https://github.com/markpolyak)
* Updates to COPY INTO grammar in Snowflake [#1884](https://github.com/sqlfluff/sqlfluff/pull/1884) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres & T-SQL: Drop Function [#1924](https://github.com/sqlfluff/sqlfluff/pull/1924) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Add Expressions to SET syntax [#1852](https://github.com/sqlfluff/sqlfluff/pull/1852) [@tunetheweb](https://github.com/tunetheweb)
* Update DbtTemplater to use JinjaTracer [#1788](https://github.com/sqlfluff/sqlfluff/pull/1788) [@barrywhart](https://github.com/barrywhart)
* L043 refinement: Add autofix for common use of CASE to fill NULL values. [#1923](https://github.com/sqlfluff/sqlfluff/pull/1923) [@jpy-git](https://github.com/jpy-git)
* New Rule L050: No leading whitespace [#1840](https://github.com/sqlfluff/sqlfluff/pull/1840) [@jpy-git](https://github.com/jpy-git)
* L050: updating to target jinja templates [#1885](https://github.com/sqlfluff/sqlfluff/pull/1885) [@jpy-git](https://github.com/jpy-git)
* New rule L051 to forbid lone JOIN [#1879](https://github.com/sqlfluff/sqlfluff/pull/1879) [@jpy-git](https://github.com/jpy-git)
* New Rule L052: Semi colon alignment [#1902](https://github.com/sqlfluff/sqlfluff/pull/1902) [@jpy-git](https://github.com/jpy-git)
* New Rule L053: Remove outer brackets from top-level statements. [#1916](https://github.com/sqlfluff/sqlfluff/pull/1916) [@jpy-git](https://github.com/jpy-git)
* New Rule L054: Inconsistent column references in GROUP BY/ORDER BY clauses. [#1917](https://github.com/sqlfluff/sqlfluff/pull/1917) [@jpy-git](https://github.com/jpy-git)
* New Rule L055: Use LEFT JOIN instead of RIGHT JOIN. [#1931](https://github.com/sqlfluff/sqlfluff/pull/1931) [@jpy-git](https://github.com/jpy-git)
* New Rule L056: 'SP_' prefix should not be used for user-defined stored procedures [#1930](https://github.com/sqlfluff/sqlfluff/pull/1930) [@jpy-git](https://github.com/jpy-git)
* Tsql partition by multiple columns [#1906](https://github.com/sqlfluff/sqlfluff/pull/1906) [@jpers36](https://github.com/jpers36)
* Added bare functions to values clause [#1876](https://github.com/sqlfluff/sqlfluff/pull/1876) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Remove unnecessary context section, from code and the docs [#1905](https://github.com/sqlfluff/sqlfluff/pull/1905) [@jacopofar](https://github.com/jacopofar)
* L036 docstring refinements [#1903](https://github.com/sqlfluff/sqlfluff/pull/1903) [@jpy-git](https://github.com/jpy-git)
* Add `exclude_rules` option for the Simple API [#1850](https://github.com/sqlfluff/sqlfluff/pull/1850) [@tunetheweb](https://github.com/tunetheweb)
* Tox improvements: Streamline development/testing environments. [#1860](https://github.com/sqlfluff/sqlfluff/pull/1860) [@jpy-git](https://github.com/jpy-git)
* Add Tox publish commands [#1853](https://github.com/sqlfluff/sqlfluff/pull/1853) [@jpy-git](https://github.com/jpy-git)
* Documentation: Change inheritance dialect example to Redshift [#1900](https://github.com/sqlfluff/sqlfluff/pull/1900) [@chwiese](https://github.com/chwiese)
* Remove failing requires.io badge [#1898](https://github.com/sqlfluff/sqlfluff/pull/1898) [@jpy-git](https://github.com/jpy-git)
* [Snowflake] Allow naked AUTOINCREMENT [#1883](https://github.com/sqlfluff/sqlfluff/pull/1883) [@gordonhart](https://github.com/gordonhart)
* Add support for curly brackets in SnowSQL ampersand variables [#1901](https://github.com/sqlfluff/sqlfluff/pull/1901) [@chwiese](https://github.com/chwiese)
* Add short form help option (-h) [#1947](https://github.com/sqlfluff/sqlfluff/pull/1947) [@jpy-git](https://github.com/jpy-git)
* Remove plaintext API key from benchmark utility [#1863](https://github.com/sqlfluff/sqlfluff/pull/1863) [@jpy-git](https://github.com/jpy-git)
* Add `skip_install` to static analysis sections of tox.ini [#1851](https://github.com/sqlfluff/sqlfluff/pull/1851) [@jpy-git](https://github.com/jpy-git)
* Move typing_extensions from `requirements_dev.txt` to `requirements.txt` [#1956](https://github.com/sqlfluff/sqlfluff/pull/1956) [@jpy-git](https://github.com/jpy-git)

## 🐛 Bug Fixes

* Fix bug where "sqlfluff fix" deletes dbt "{% snapshot %}" line [#1907](https://github.com/sqlfluff/sqlfluff/pull/1907) [@barrywhart](https://github.com/barrywhart)
* Fix subquery bug in L026 [#1948](https://github.com/sqlfluff/sqlfluff/pull/1948) [@jpy-git](https://github.com/jpy-git)
* Fix bug where L041 was confused by L016's placement of newlines in the parse tree [#1904](https://github.com/sqlfluff/sqlfluff/pull/1904) [@barrywhart](https://github.com/barrywhart)
* Fix progressbar artifacts within linter errors [#1873](https://github.com/sqlfluff/sqlfluff/pull/1873) [@adam-tokarski](https://github.com/adam-tokarski)
* Correct Snowflake warehouse sizes [#1872](https://github.com/sqlfluff/sqlfluff/pull/1872) [@jpy-git](https://github.com/jpy-git)
* Fixed Delimited() logic, added T-SQL grammar [#1894](https://github.com/sqlfluff/sqlfluff/pull/1894) [@WittierDinosaur](https://github.com/WittierDinosaur)
* L036 refinement - FROM clause interaction [#1893](https://github.com/sqlfluff/sqlfluff/pull/1893) [@jpy-git](https://github.com/jpy-git)
* Add missing chardet install in setup.py [#1928](https://github.com/sqlfluff/sqlfluff/pull/1928) [@jpy-git](https://github.com/jpy-git)
* Fix misplaced TableAliasInfo in L031 documentation [#1946](https://github.com/sqlfluff/sqlfluff/pull/1946) [@jpy-git](https://github.com/jpy-git)
* Fix broken link to external SQL style guide [#1918](https://github.com/sqlfluff/sqlfluff/pull/1918) [@kevinmarsh](https://github.com/kevinmarsh)



## [0.8.1] - 2021-11-07

## What’s Changed

Fixes missing dependency issue with 0.8.0 for `tqdm`, plus add a test to ensure this does not happen again.

## 🐛 Bug Fixes

* Fix: add tqdm to setup.py installation requirements [#1842](https://github.com/sqlfluff/sqlfluff/pull/1842) [@skykasko](https://github.com/skykasko)
* Add test to ensure pip install works [#1843](https://github.com/sqlfluff/sqlfluff/pull/1843) [@tunetheweb](https://github.com/tunetheweb)


## [0.8.0] - 2021-11-07

## What’s Changed

This release brings an improvement to the performance of the parser, a rebuild of the Jinja Templater, and a progress bar for the CLI. Lots of dialect improvements have also been done. Full list of changes below:

## 🚀 Enhancements

* Updated L009 logic to only allow a single trailing newline. [#1838](https://github.com/sqlfluff/sqlfluff/pull/1838) [@jpy-git](https://github.com/jpy-git)
* Progressbar utility [#1609](https://github.com/sqlfluff/sqlfluff/pull/1609) [@adam-tokarski](https://github.com/adam-tokarski)
* Teradata dialect: Add support for SEL form of SELECT [#1776](https://github.com/sqlfluff/sqlfluff/pull/1776) [@samlader](https://github.com/samlader)
* Added trigger support in ANSI - and extended it in Postgres [#1818](https://github.com/sqlfluff/sqlfluff/pull/1818) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Exasol: Make references more strict [#1829](https://github.com/sqlfluff/sqlfluff/pull/1829) [@sti0](https://github.com/sti0)
* Hive: INSERT statement support [#1828](https://github.com/sqlfluff/sqlfluff/pull/1828) [@mifercre](https://github.com/mifercre)
* ANSI: Add TABLESAMPLE support [#1811](https://github.com/sqlfluff/sqlfluff/pull/1811) [@CrossNox](https://github.com/CrossNox)
* T-SQL: Support trailing commas in CREATE TABLE [#1817](https://github.com/sqlfluff/sqlfluff/pull/1817) [@tommydb](https://github.com/tommydb)
* Spark3: Add CREATE VIEW support [#1813](https://github.com/sqlfluff/sqlfluff/pull/1813) [@DipeshCS](https://github.com/DipeshCS)
* BigQuery: Support PIVOT and UNPIVOT [#1794](https://github.com/sqlfluff/sqlfluff/pull/1794) [@tunetheweb](https://github.com/tunetheweb)
* L029: Optionally check quoted identifiers in addition to naked identifiers [#1775](https://github.com/sqlfluff/sqlfluff/pull/1775) [@jpers36](https://github.com/jpers36)
* Add sysdate to Redshift as a bare function [#1789](https://github.com/sqlfluff/sqlfluff/pull/1789) [@tdstark](https://github.com/tdstark)
* Robust Jinja raw/template mapping [#1678](https://github.com/sqlfluff/sqlfluff/pull/1678) [@barrywhart](https://github.com/barrywhart)
* Add CREATE TABLE AS to Postgres and Redshift [#1785](https://github.com/sqlfluff/sqlfluff/pull/1785) [@tdstark](https://github.com/tdstark)
* Improve Parser Performance By Caching Values [#1744](https://github.com/sqlfluff/sqlfluff/pull/1744) [@WittierDinosaur](https://github.com/WittierDinosaur)
* templater-dbt: Change dbt dependency to dbt-core [#1786](https://github.com/sqlfluff/sqlfluff/pull/1786) [@amardeep](https://github.com/amardeep)
* T-SQL: Create Schema definition [#1773](https://github.com/sqlfluff/sqlfluff/pull/1773) [@jpers36](https://github.com/jpers36)
* T-SQL: allow optional brackets for column default constraints [#1760](https://github.com/sqlfluff/sqlfluff/pull/1760) [@nevado](https://github.com/nevado)
* Postgres: Support parameters and identifiers prepended with _ and containing $ [#1765](https://github.com/sqlfluff/sqlfluff/pull/1765) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres: Added support for double precision [#1764](https://github.com/sqlfluff/sqlfluff/pull/1764) [@WittierDinosaur](https://github.com/WittierDinosaur)
* "sqlfluff fix": Write to a temporary .sql file first [#1763](https://github.com/sqlfluff/sqlfluff/pull/1763) [@barrywhart](https://github.com/barrywhart)
* Update older dbt dependency [#1756](https://github.com/sqlfluff/sqlfluff/pull/1756) [@alanmcruickshank](https://github.com/alanmcruickshank)
* T-SQL: add IDENTITY column constraint [#1757](https://github.com/sqlfluff/sqlfluff/pull/1757) [@nevado](https://github.com/nevado)
* Update CI to run under Python 3.10 [#1739](https://github.com/sqlfluff/sqlfluff/pull/1739) [@rooterkyberian](https://github.com/rooterkyberian)
* MySQL: Add drop index support [#1738](https://github.com/sqlfluff/sqlfluff/pull/1738) [@fatelei](https://github.com/fatelei)
* Snowflake dialect improvements [#1737](https://github.com/sqlfluff/sqlfluff/pull/1737) [@tunetheweb](https://github.com/tunetheweb)
* Add missing test case [#1735](https://github.com/sqlfluff/sqlfluff/pull/1735) [@tunetheweb](https://github.com/tunetheweb)

## 🐛 Bug Fixes

* Fix: Add missing init file to sqlfluff.core.templaters.slicers [#1826](https://github.com/sqlfluff/sqlfluff/pull/1826) [@CrossNox](https://github.com/CrossNox)
* Hive: Fix order of CREATE TEMPORARY EXTERNAL TABLE [#1825](https://github.com/sqlfluff/sqlfluff/pull/1825) [@mifercre](https://github.com/mifercre)
* T-SQL: add AS keyword as optional in PIVOT-UNPIVOT [#1807](https://github.com/sqlfluff/sqlfluff/pull/1807) [@tkachenkomaria244](https://github.com/tkachenkomaria244)
* Prevent L019 plus L034 corrupting SQL [#1803](https://github.com/sqlfluff/sqlfluff/pull/1803) [@barrywhart](https://github.com/barrywhart)
* L028 fix - Allow SELECT column alias in WHERE clauses for certain dialects [#1796](https://github.com/sqlfluff/sqlfluff/pull/1796) [@tunetheweb](https://github.com/tunetheweb)
* Comment out instructions in GitHub templates [#1792](https://github.com/sqlfluff/sqlfluff/pull/1792) [@tunetheweb](https://github.com/tunetheweb)
* Fix internal error in L016 when template/whitespace-only line too long [#1795](https://github.com/sqlfluff/sqlfluff/pull/1795) [@barrywhart](https://github.com/barrywhart)
* Fix L049 to allow = NULL in SET clauses [#1791](https://github.com/sqlfluff/sqlfluff/pull/1791) [@tunetheweb](https://github.com/tunetheweb)
* Hive: Fix bug in CREATE TABLE WITH syntax [#1790](https://github.com/sqlfluff/sqlfluff/pull/1790) [@iajoiner](https://github.com/iajoiner)
* Fixed encoding error when linting to file [#1787](https://github.com/sqlfluff/sqlfluff/pull/1787) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Fix L012 documentation [#1782](https://github.com/sqlfluff/sqlfluff/pull/1782) [@jpers36](https://github.com/jpers36)
* T-SQL: fix quote alias [#1766](https://github.com/sqlfluff/sqlfluff/pull/1766) [@jpers36](https://github.com/jpers36)
* Fix incorrect indentation issue [#1733](https://github.com/sqlfluff/sqlfluff/pull/1733) [@tunetheweb](https://github.com/tunetheweb)
* T-SQL: Fix OVER functionality for functions [#1731](https://github.com/sqlfluff/sqlfluff/pull/1731) [@jpers36](https://github.com/jpers36)

## [0.7.1] - 2021-10-22

## What’s Changed

Highlights of this release contains a lot of T-SQL dialect improvements (shout out to @jpers36 for most of these!). We also added Spark3 as a new dialect thanks to @R7L208. The complete list of changes are shown below.

## 🚀 Enhancements

* T-SQL: Add rank functions  [#1725](https://github.com/sqlfluff/sqlfluff/pull/1725) [@jpers36](https://github.com/jpers36)
* Spark3 Dialect Support [#1706](https://github.com/sqlfluff/sqlfluff/pull/1706) [@R7L208](https://github.com/R7L208)
* Postgres Array Support [#1722](https://github.com/sqlfluff/sqlfluff/pull/1722) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Hive: Add LEFT SEMI JOIN support [#1718](https://github.com/sqlfluff/sqlfluff/pull/1718) [@fatelei](https://github.com/fatelei)
* MySQL: Change and drop column in alter table [#1670](https://github.com/sqlfluff/sqlfluff/pull/1670) [@MontealegreLuis](https://github.com/MontealegreLuis)
* Added type hints to some rule files [#1616](https://github.com/sqlfluff/sqlfluff/pull/1616) [@ttomasz](https://github.com/ttomasz)
* Added Redshift to README [#1720](https://github.com/sqlfluff/sqlfluff/pull/1720) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Exasol: Fix create table statement [#1700](https://github.com/sqlfluff/sqlfluff/pull/1700) [@sti0](https://github.com/sti0)
* T-SQL: Add optional delimiter to SET [#1717](https://github.com/sqlfluff/sqlfluff/pull/1717) [@jpers36](https://github.com/jpers36)
* T-SQL: Escaped quotes [#1715](https://github.com/sqlfluff/sqlfluff/pull/1715) [@jpers36](https://github.com/jpers36)
* T-SQL: SELECT INTO [#1714](https://github.com/sqlfluff/sqlfluff/pull/1714) [@jpers36](https://github.com/jpers36)
* Postgres: Added support for psql variables [#1709](https://github.com/sqlfluff/sqlfluff/pull/1709) [@WittierDinosaur](https://github.com/WittierDinosaur)
* T-SQL: split location clause out from index clause [#1711](https://github.com/sqlfluff/sqlfluff/pull/1711) [@jpers36](https://github.com/jpers36)
* T-SQL: Override ANSI HAVING [#1707](https://github.com/sqlfluff/sqlfluff/pull/1707) [@jpers36](https://github.com/jpers36)
* T-SQL: Add UPDATE STATISTICS [#1703](https://github.com/sqlfluff/sqlfluff/pull/1703) [@jpers36](https://github.com/jpers36)
* T-SQL: CTAS Option Clause [#1705](https://github.com/sqlfluff/sqlfluff/pull/1705) [@jpers36](https://github.com/jpers36)
* T-SQL: DECLARE has optional AS [#1704](https://github.com/sqlfluff/sqlfluff/pull/1704) [@jpers36](https://github.com/jpers36)
* T-SQL: DROP STATISTICS and INDEX [#1698](https://github.com/sqlfluff/sqlfluff/pull/1698) [@jpers36](https://github.com/jpers36)
* T-SQL: CTAS select can be optionally bracketed [#1697](https://github.com/sqlfluff/sqlfluff/pull/1697) [@jpers36](https://github.com/jpers36)
* Exasol: Make function_script_terminator more strict [#1696](https://github.com/sqlfluff/sqlfluff/pull/1696) [@sti0](https://github.com/sti0)
* T-SQL distribution index location [#1695](https://github.com/sqlfluff/sqlfluff/pull/1695) [@jpers36](https://github.com/jpers36)
* T-SQL: allow for non-alphanumeric initial characters in delimited identifiers [#1693](https://github.com/sqlfluff/sqlfluff/pull/1693) [@jpers36](https://github.com/jpers36)
* T-SQL: allow for semi-colon after BEGIN in a BEGIN/END block [#1694](https://github.com/sqlfluff/sqlfluff/pull/1694) [@jpers36](https://github.com/jpers36)
* Exasol: Fix adapter script syntax [#1692](https://github.com/sqlfluff/sqlfluff/pull/1692) [@sti0](https://github.com/sti0)
* T-SQL: Basic EXECUTE functionality [#1691](https://github.com/sqlfluff/sqlfluff/pull/1691) [@jpers36](https://github.com/jpers36)
* T-SQL: Add #, @ to valid identifier characters [#1690](https://github.com/sqlfluff/sqlfluff/pull/1690) [@jpers36](https://github.com/jpers36)
* T-SQL - add support for Filegroups in table create [#1689](https://github.com/sqlfluff/sqlfluff/pull/1689) [@nevado](https://github.com/nevado)
* Exclude Exasol scripts from rule L003 [#1684](https://github.com/sqlfluff/sqlfluff/pull/1684) [@tunetheweb](https://github.com/tunetheweb)
* Added PostGIS keyword data types to Postgres [#1686](https://github.com/sqlfluff/sqlfluff/pull/1686) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Indent LIMIT values if on separate line [#1683](https://github.com/sqlfluff/sqlfluff/pull/1683) [@tunetheweb](https://github.com/tunetheweb)
* Postgres: Added support for SELECT INTO statements [#1676](https://github.com/sqlfluff/sqlfluff/pull/1676) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Allow :: casting of CASE statements [#1657](https://github.com/sqlfluff/sqlfluff/pull/1657) [@tunetheweb](https://github.com/tunetheweb)
* Add more keywords to Redhift and BigQuery to avoid errors [#1671](https://github.com/sqlfluff/sqlfluff/pull/1671) [@tunetheweb](https://github.com/tunetheweb)
* T-SQL begin end delimiter [#1664](https://github.com/sqlfluff/sqlfluff/pull/1664) [@jpers36](https://github.com/jpers36)
* Teradata: Added date as bare function for [#1663](https://github.com/sqlfluff/sqlfluff/pull/1663) [@anzelpwj](https://github.com/anzelpwj)
* T-SQL: CREATE STATISTICS [#1662](https://github.com/sqlfluff/sqlfluff/pull/1662) [@jpers36](https://github.com/jpers36)
* T-SQL table and query hints [#1661](https://github.com/sqlfluff/sqlfluff/pull/1661) [@jpers36](https://github.com/jpers36)
* T-SQL: Allow spaces in qualified names [#1654](https://github.com/sqlfluff/sqlfluff/pull/1654) [@jpers36](https://github.com/jpers36)

## 🐛 Bug Fixes

* EXASOL: Fix typo in alter_table_statement [#1726](https://github.com/sqlfluff/sqlfluff/pull/1726) [@sti0](https://github.com/sti0)
* Fix markdown links in production.rst [#1721](https://github.com/sqlfluff/sqlfluff/pull/1721) [@asottile](https://github.com/asottile)
* Correct contributing testing information [#1702](https://github.com/sqlfluff/sqlfluff/pull/1702) [@adam-tokarski](https://github.com/adam-tokarski)
* More ORDER BY clarifications [#1681](https://github.com/sqlfluff/sqlfluff/pull/1681) [@tunetheweb](https://github.com/tunetheweb)
* Fix T-SQL L025 linter exception [#1677](https://github.com/sqlfluff/sqlfluff/pull/1677) [@tunetheweb](https://github.com/tunetheweb)
* Improve Jinja whitespace handling in rules [#1647](https://github.com/sqlfluff/sqlfluff/pull/1647) [@barrywhart](https://github.com/barrywhart)


## [0.7.0] - 2021-10-14

**BREAKING CHANGE**

This release extracts the dbt templater to a separately installable plugin
[sqlfluff-templater-dbt](https://pypi.org/project/sqlfluff-templater-dbt/).
For users who take advantage of the dbt templater see the
[updated docs on how to migrate](https://docs.sqlfluff.com/en/latest/configuration.html#installation-configuration).
It also adds the `redshift` dialect and removes the `exasol_fs` dialect which has been merged
into the `exasol` dialect.

## What’s Changed
* src/sqlfluff/core/linter: Improve ignore file processing [#1650](https://github.com/sqlfluff/sqlfluff/pull/1650) [@CyberShadow](https://github.com/CyberShadow)
* Misc documentation updates [#1644](https://github.com/sqlfluff/sqlfluff/pull/1644) [@tunetheweb](https://github.com/tunetheweb)
* Segregate dbt plugin tests [#1610](https://github.com/sqlfluff/sqlfluff/pull/1610) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Add initial Redshift support [#1641](https://github.com/sqlfluff/sqlfluff/pull/1641) [@tunetheweb](https://github.com/tunetheweb)
* Update docs for dbt templater, improve error messages when not installed. [#1583](https://github.com/sqlfluff/sqlfluff/pull/1583) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Make templaters pluggable and move the dbt templater into a plugin [#1264](https://github.com/sqlfluff/sqlfluff/pull/1264) [@alanmcruickshank](https://github.com/alanmcruickshank)

## 🚀 Enhancements

* T-SQL: CTAS delimiter [#1652](https://github.com/sqlfluff/sqlfluff/pull/1652) [@jpers36](https://github.com/jpers36)
* T-SQL: Allow for multiple variables DECLAREd in the same statement [#1651](https://github.com/sqlfluff/sqlfluff/pull/1651) [@jpers36](https://github.com/jpers36)
* T-SQL: Allow DECLARE/SET statements to parse using ExpressionStatement [#1649](https://github.com/sqlfluff/sqlfluff/pull/1649) [@jpers36](https://github.com/jpers36)
* T-SQL PRINT statement parsing [#1648](https://github.com/sqlfluff/sqlfluff/pull/1648) [@jpers36](https://github.com/jpers36)
* Better date function for tsql [#1636](https://github.com/sqlfluff/sqlfluff/pull/1636) [@tunetheweb](https://github.com/tunetheweb)
* T-SQL: Allow for multiple statements in a procedure [#1637](https://github.com/sqlfluff/sqlfluff/pull/1637) [@jpers36](https://github.com/jpers36)
* T-SQL: Allow for !>, !< operators [#1640](https://github.com/sqlfluff/sqlfluff/pull/1640) [@jpers36](https://github.com/jpers36)
* T-SQL: Fix GROUP BY delimiter [#1635](https://github.com/sqlfluff/sqlfluff/pull/1635) [@jpers36](https://github.com/jpers36)
* T-SQL: Fix DROP delimiter [#1633](https://github.com/sqlfluff/sqlfluff/pull/1633) [@jpers36](https://github.com/jpers36)
* T-SQL: +RENAME statement for Azure Synapse Analytics [#1631](https://github.com/sqlfluff/sqlfluff/pull/1631) [@jpers36](https://github.com/jpers36)
* T-SQL: Fix CASTing variables [#1627](https://github.com/sqlfluff/sqlfluff/pull/1627) [@jpers36](https://github.com/jpers36)
* Snowflake: Add implementation for CREATE TASK statement [#1597](https://github.com/sqlfluff/sqlfluff/pull/1597) [#1603](https://github.com/sqlfluff/sqlfluff/pull/1603) [@JoeHut](https://github.com/JoeHut)
* Allow global config for rule testcases [#1580](https://github.com/sqlfluff/sqlfluff/pull/1580) [@sti0](https://github.com/sti0)
* Snowflake dollar sign literals [#1591](https://github.com/sqlfluff/sqlfluff/pull/1591) [@myschkyna](https://github.com/myschkyna)
* Rename test/fixtures/parser directory to test/fixtures/dialects [#1585](https://github.com/sqlfluff/sqlfluff/pull/1585) [@tunetheweb](https://github.com/tunetheweb)
* Rename keyword files [#1584](https://github.com/sqlfluff/sqlfluff/pull/1584) [@tunetheweb](https://github.com/tunetheweb)
* Add some more unreserved keywords to BigQuery [#1588](https://github.com/sqlfluff/sqlfluff/pull/1588) [@tunetheweb](https://github.com/tunetheweb)
* Increase minimum runs before coverage report is issued [#1596](https://github.com/sqlfluff/sqlfluff/pull/1596) [@tunetheweb](https://github.com/tunetheweb)
* Snowflake: Support CURRENT_TIMESTAMP as a column default value [#1578](https://github.com/sqlfluff/sqlfluff/pull/1578) [@wong-codaio](https://github.com/wong-codaio)
* T-SQL temp tables [#1574](https://github.com/sqlfluff/sqlfluff/pull/1574) [@jpers36](https://github.com/jpers36)

## 🐛 Bug Fixes

* Fix NoneType exception in L031 [#1643](https://github.com/sqlfluff/sqlfluff/pull/1643) [@tunetheweb](https://github.com/tunetheweb)
* Stop rule L048 complaining if literal is followed by a semicolon [#1638](https://github.com/sqlfluff/sqlfluff/pull/1638) [@tunetheweb](https://github.com/tunetheweb)
* L031 desc updated to cover both 'from' and 'join' [#1625](https://github.com/sqlfluff/sqlfluff/pull/1625) [@nevado](https://github.com/nevado)
* Snowflake auto increments fixes [#1620](https://github.com/sqlfluff/sqlfluff/pull/1620) [@myschkyna](https://github.com/myschkyna)
* Fix DECLARE Delimitation [#1615](https://github.com/sqlfluff/sqlfluff/pull/1615) [@jpers36](https://github.com/jpers36)
* Snowflake drop column fixes [#1618](https://github.com/sqlfluff/sqlfluff/pull/1618) [@myschkyna](https://github.com/myschkyna)
* T-SQL: fix statement delimitation [#1612](https://github.com/sqlfluff/sqlfluff/pull/1612) [@jpers36](https://github.com/jpers36)
* Snowflake: Fixed data type casting not working in `SET` statement [#1604](https://github.com/sqlfluff/sqlfluff/pull/1604) [@wong-codaio](https://github.com/wong-codaio)
* Postgres dialect: Fix parse error for "on delete", "on update" clauses in column constraints [#1586](https://github.com/sqlfluff/sqlfluff/pull/1586) [@samlader](https://github.com/samlader)
* Fix AttributeError: 'NoneType' object has no attribute 'get_child' error with rule L031 [#1595](https://github.com/sqlfluff/sqlfluff/pull/1595) [@barrywhart](https://github.com/barrywhart)
* Fix zero length templated file bug. [#1577](https://github.com/sqlfluff/sqlfluff/pull/1577) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Fully remove exasol_fs dialect and bump version [#1573](https://github.com/sqlfluff/sqlfluff/pull/1573) [@alanmcruickshank](https://github.com/alanmcruickshank)


## [0.6.9] - 2021-10-08

Another dbt bugfix from 0.6.7 and 0.6.8, plus a host of dialect and syntax improvements.

## 🚀 Enhancements
* Correct and expand Snowflake CREATE TABLE syntax [#1567] [@tunetheweb](https://github.com/tunetheweb)
* Support brackets in Postgres Meta commands [#1548](https://github.com/sqlfluff/sqlfluff/pull/1548) [@tunetheweb](https://github.com/tunetheweb)
* added type hints to rule files [#1515](https://github.com/sqlfluff/sqlfluff/pull/1515) [@ttomasz](https://github.com/ttomasz)
* Update Rule L028 to handle T-SQL PIVOT columns [#1545](https://github.com/sqlfluff/sqlfluff/pull/1545) [@tunetheweb](https://github.com/tunetheweb)
* T-SQL IF/ELSE [#1564](https://github.com/sqlfluff/sqlfluff/pull/1564) [@jpers36](https://github.com/jpers36)
* Enums for format types and colors added [#1558](https://github.com/sqlfluff/sqlfluff/pull/1558) [@adam-tokarski](https://github.com/adam-tokarski)
* Add dbt 0.21.0 to the test suite [#1566](https://github.com/sqlfluff/sqlfluff/pull/1566) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Merge EXASOL_FS dialect into EXASOL dialect [#1498](https://github.com/sqlfluff/sqlfluff/pull/1498) [@sti0](https://github.com/sti0)
* T-SQL - BEGIN/END blocks [#1553](https://github.com/sqlfluff/sqlfluff/pull/1553) [@jpers36](https://github.com/jpers36)
* Small refactor with type hints and string formatting [#1525](https://github.com/sqlfluff/sqlfluff/pull/1525) [@adam-tokarski](https://github.com/adam-tokarski)
* Add Github Preview Image [#1557](https://github.com/sqlfluff/sqlfluff/pull/1557) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Support SETOF in Postgres [#1522](https://github.com/sqlfluff/sqlfluff/pull/1522) [@tunetheweb](https://github.com/tunetheweb)
* Support Double Precision in ANSI [#1524](https://github.com/sqlfluff/sqlfluff/pull/1524) [@tunetheweb](https://github.com/tunetheweb)
* Support LATERAL joins in Postgres [#1519](https://github.com/sqlfluff/sqlfluff/pull/1519) [@adam-tokarski](https://github.com/adam-tokarski)
* Add a rule to warn on "= NULL" or "<> NULL" comparisons [#1527](https://github.com/sqlfluff/sqlfluff/pull/1527) [@barrywhart](https://github.com/barrywhart)
* Support Group and Groups as table names [#1546](https://github.com/sqlfluff/sqlfluff/pull/1546) [@tunetheweb](https://github.com/tunetheweb)
* Support more complex IN (...) expressions [#1550](https://github.com/sqlfluff/sqlfluff/pull/1550) [@tunetheweb](https://github.com/tunetheweb)
* Support CROSS APPLY and OUTER APPLY and TOP in T-SQL [#1551](https://github.com/sqlfluff/sqlfluff/pull/1551) [@tunetheweb](https://github.com/tunetheweb)
* Add support for WITHOUT ROWID to SQLite [#1531](https://github.com/sqlfluff/sqlfluff/pull/1531) [@tunetheweb](https://github.com/tunetheweb)
* Postgres: add `CONCURRENTLY` and `FINALIZE` keywords to `DETACH PARTITION` [#1529](https://github.com/sqlfluff/sqlfluff/pull/1529) [@kevinmarsh](https://github.com/kevinmarsh)
* Better support of MySQL CREATE TABLE TIMESTAMP/DATESTAMP [#1530](https://github.com/sqlfluff/sqlfluff/pull/1530) [@tunetheweb](https://github.com/tunetheweb)
* "Found unparsable section" instead of stack trace when multiple semicolons provided [#1517](https://github.com/sqlfluff/sqlfluff/pull/1517) [@adam-tokarski](https://github.com/adam-tokarski)

## 🐛 Bug Fixes
* Fix test coverage [#1569](https://github.com/sqlfluff/sqlfluff/pull/1569) [@tunetheweb](https://github.com/tunetheweb)
* Remove lint_templated_tokens as no longer does anything [#1570](https://github.com/sqlfluff/sqlfluff/pull/1570) [@tunetheweb](https://github.com/tunetheweb)
* Fix broken block comments in exasol [#1565](https://github.com/sqlfluff/sqlfluff/pull/1565) [@sti0](https://github.com/sti0)
* Rethink sequence_files in dbt templater. [#1563](https://github.com/sqlfluff/sqlfluff/pull/1563) [@alanmcruickshank](https://github.com/alanmcruickshank)
* T-SQL: fix STRING_AGG() WITHIN GROUP clause [#1559](https://github.com/sqlfluff/sqlfluff/pull/1559) [@jpers36](https://github.com/jpers36)
* fix spelling: occurrence>occurrence [#1507](https://github.com/sqlfluff/sqlfluff/pull/1507) [@jpers36](https://github.com/jpers36)


## [0.6.8] - 2021-10-05

Fixed a DBT bug introduced in 0.6.7 - apologies!

## What’s Changed

SQLFluff can't find dbt models [#1513](https://github.com/sqlfluff/sqlfluff/pull/1513) [@barrywhart](https://github.com/barrywhart)
T-SQL: Support for unicode literals [#1511](https://github.com/sqlfluff/sqlfluff/pull/1511) [@adam-tokarski](https://github.com/adam-tokarski)


## [0.6.7] - 2021-10-04

Lots of fixes to our rules (particularly when running `sqlfluff fix`, and particularly for Jinja and DBT templates). We also have good improvements to Exasol, Snowflake, and T-SQL dialects amongst others. Plus we added Hive and SQLite as supported dialects!

## What’s Changed
* Snowflake better WAREHOUSE and CREATE (EXTERNAL) TABLES support [#1508](https://github.com/sqlfluff/sqlfluff/pull/1508) [@tunetheweb](https://github.com/tunetheweb)
* Exasol: Fix typo in `REORGANIZE` statement [#1509](https://github.com/sqlfluff/sqlfluff/pull/1509) [@sti0](https://github.com/sti0)
* Fix bug that can prevent linting ephemeral dbt models [#1496](https://github.com/sqlfluff/sqlfluff/pull/1496) [@barrywhart](https://github.com/barrywhart)
* Disable rules L026 and L028 for BigQuery by default, with option to re-enable [#1504](https://github.com/sqlfluff/sqlfluff/pull/1504) [@tunetheweb](https://github.com/tunetheweb)
* BigQuery keywords [#1506](https://github.com/sqlfluff/sqlfluff/pull/1506) [@tunetheweb](https://github.com/tunetheweb)
* Inline --noqa not always honoured by "sqlfluff fix" [#1502](https://github.com/sqlfluff/sqlfluff/pull/1502) [@barrywhart](https://github.com/barrywhart)
* Snowflake - fix parsing of UNPIVOT [#1505](https://github.com/sqlfluff/sqlfluff/pull/1505) [@michael-the1](https://github.com/michael-the1)
* Better parsing of DATEADD function [#1486](https://github.com/sqlfluff/sqlfluff/pull/1486) [@jpers36](https://github.com/jpers36)
* Fix handling of ISNULL and NOTNULL keywords [#1483](https://github.com/sqlfluff/sqlfluff/pull/1483) [@leamingrad](https://github.com/leamingrad)
* Improved test cases names [#1501](https://github.com/sqlfluff/sqlfluff/pull/1501) [@ttomasz](https://github.com/ttomasz)
* Exasol: Fix CREATE TABLE in-/outline constraint / Adjusted DISTRIBUTE/PARTITION clause [#1491](https://github.com/sqlfluff/sqlfluff/pull/1491) [@sti0](https://github.com/sti0)
* Add support for SnowSQL variables [#1497](https://github.com/sqlfluff/sqlfluff/pull/1497) [@samlader](https://github.com/samlader)
* Ignore erroneous newline segments in L016 (e.g. Jinja for loops) [#1494](https://github.com/sqlfluff/sqlfluff/pull/1494) [@tunetheweb](https://github.com/tunetheweb)
* Indentation error on Jinja templated test case [#1444](https://github.com/sqlfluff/sqlfluff/pull/1444) [@barrywhart](https://github.com/barrywhart)
* Improve EXASOL dialect [#1484](https://github.com/sqlfluff/sqlfluff/pull/1484) [@sti0](https://github.com/sti0)
* T-SQL dialect - +support for CONVERT() special function [#1489](https://github.com/sqlfluff/sqlfluff/pull/1489) [@jpers36](https://github.com/jpers36)
* Allow Postgres column references to use `AT TIME ZONE` [#1485](https://github.com/sqlfluff/sqlfluff/pull/1485) [@leamingrad](https://github.com/leamingrad)
* T-SQL dialect - provide alternate ASA PR incorporating ASA into T-SQL [#1478](https://github.com/sqlfluff/sqlfluff/pull/1478) [@jpers36](https://github.com/jpers36)
* Modest parser performance improvement [#1475](https://github.com/sqlfluff/sqlfluff/pull/1475) [@NathanHowell](https://github.com/NathanHowell)
* Disable rule L033 for dialects that do not support it (e.g. Exasol, Postgres) [#1482](https://github.com/sqlfluff/sqlfluff/pull/1482) [@tunetheweb](https://github.com/tunetheweb)
* Adding a new BaseFileSegment class for FileSegments to inherit from [#1473](https://github.com/sqlfluff/sqlfluff/pull/1473) [@sti0](https://github.com/sti0)
* EXASOL_FS: Fix adapter script type [#1480](https://github.com/sqlfluff/sqlfluff/pull/1480) [@sti0](https://github.com/sti0)
* Dialect/tsql update - added pivot / unpivot, view support, sequence support on table creation [#1469](https://github.com/sqlfluff/sqlfluff/pull/1469) [@ericmuijs](https://github.com/ericmuijs)
* Correct typo in SQLFluff name [#1470](https://github.com/sqlfluff/sqlfluff/pull/1470) [@tunetheweb](https://github.com/tunetheweb)
* Stop L008 from adding spaces for simple SELECTs [#1461](https://github.com/sqlfluff/sqlfluff/pull/1461) [@CyberShadow](https://github.com/CyberShadow)
* Add SQLite dialect [#1453](https://github.com/sqlfluff/sqlfluff/pull/1453) [@tunetheweb](https://github.com/tunetheweb)
* Fix Windows Clause for Exasol [#1463](https://github.com/sqlfluff/sqlfluff/pull/1463) [@tunetheweb](https://github.com/tunetheweb)
* Add CHECK constraint syntax to ANSI SQL [#1451](https://github.com/sqlfluff/sqlfluff/pull/1451) [@tunetheweb](https://github.com/tunetheweb)
* Move Exasol test statements fixtures from Python to SQL files [#1449](https://github.com/sqlfluff/sqlfluff/pull/1449) [@tunetheweb](https://github.com/tunetheweb)
* fix spelling of "preceding" [#1455](https://github.com/sqlfluff/sqlfluff/pull/1455) [@jpers36](https://github.com/jpers36)
* Add NORMALIZE to Teradata dialect [#1448](https://github.com/sqlfluff/sqlfluff/pull/1448) [@tunetheweb](https://github.com/tunetheweb)
* Add @ and $ symbols to Exasol to avoid lexing errors [#1447](https://github.com/sqlfluff/sqlfluff/pull/1447) [@tunetheweb](https://github.com/tunetheweb)
* Stop fix adding then removing whitespace [#1443](https://github.com/sqlfluff/sqlfluff/pull/1443) [@barrywhart](https://github.com/barrywhart)
* Stop exception in L016 for long Jinja comments [#1440](https://github.com/sqlfluff/sqlfluff/pull/1440) [@tunetheweb](https://github.com/tunetheweb)
* Fix some issues where the SQL file is corrupted by lint "fixes" in or near Jinja loops [#1431](https://github.com/sqlfluff/sqlfluff/pull/1431) [@barrywhart](https://github.com/barrywhart)
* T-SQL: Remove Limit and NamedWindow segments as not supported in T-SQL [#1420](https://github.com/sqlfluff/sqlfluff/pull/1420) [@jpers36](https://github.com/jpers36)
* Fix runtime error (IndexError ) when linting file with jinja "if" [#1430](https://github.com/sqlfluff/sqlfluff/pull/1430) [@barrywhart](https://github.com/barrywhart)
* Add Hive dialect (#985) [@satish-ravi](https://github.com/satish-ravi)
* Further fix for L036 [#1428](https://github.com/sqlfluff/sqlfluff/pull/1428) [@tunetheweb](https://github.com/tunetheweb)
* Add default parameter to dbt "var" macro stub [#1426](https://github.com/sqlfluff/sqlfluff/pull/1426) [@CyberShadow](https://github.com/CyberShadow)


## [0.6.6] - 2021-09-20

Fixed some of our autofix rules where running `fix` sometimes made unintended changes. Added config to rules L011 and L012 to allow preferring implicit aliasing. Also further improved our Postgres support and documentation.

### What’s Changed
* Rule L036 bug fixes [#1427](https://github.com/sqlfluff/sqlfluff/pull/1427) [@tunetheweb](https://github.com/tunetheweb)
* Added support for psql meta commands to Postgres [#1423](https://github.com/sqlfluff/sqlfluff/pull/1423) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Remaining line endings [#1415](https://github.com/sqlfluff/sqlfluff/pull/1415) [@tunetheweb](https://github.com/tunetheweb)
* T-SQL: Remove match possibilities for segments with no T-SQL equivalent [#1416](https://github.com/sqlfluff/sqlfluff/pull/1416) [@jpers36](https://github.com/jpers36)
* Fix generate error on test file with just a comment [#1413](https://github.com/sqlfluff/sqlfluff/pull/1413) [@tunetheweb](https://github.com/tunetheweb)
* Misc fixes to workflow files [#1412](https://github.com/sqlfluff/sqlfluff/pull/1412) [@tunetheweb](https://github.com/tunetheweb)
* Added support for escape character strings to Postgres [#1409](https://github.com/sqlfluff/sqlfluff/pull/1409) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Issue 845: L016 should compute line length prior to template expansion [#1411](https://github.com/sqlfluff/sqlfluff/pull/1411) [@barrywhart](https://github.com/barrywhart)
* Add .editorconfig config and enforce style rules [#1410](https://github.com/sqlfluff/sqlfluff/pull/1410) [@tunetheweb](https://github.com/tunetheweb)
* Allow optional enforcing of implicit aliasing of tables (L011) and columns (L012) [#1402](https://github.com/sqlfluff/sqlfluff/pull/1402) [@tunetheweb](https://github.com/tunetheweb)
* Better error messages on error [#1407](https://github.com/sqlfluff/sqlfluff/pull/1407) [@tunetheweb](https://github.com/tunetheweb)
* Add README on how to generate docs [#1403](https://github.com/sqlfluff/sqlfluff/pull/1403) [@tunetheweb](https://github.com/tunetheweb)
* Fix extra underscores in case rules (L010 and L014) [#1396](https://github.com/sqlfluff/sqlfluff/pull/1396) [@tunetheweb](https://github.com/tunetheweb)
* Remove unused deps in tox test docbuild [#1406](https://github.com/sqlfluff/sqlfluff/pull/1406) [@zhongjiajie](https://github.com/zhongjiajie)
* Prevent CodeCov commenting on coverage differences too early [#1404](https://github.com/sqlfluff/sqlfluff/pull/1404) [@tunetheweb](https://github.com/tunetheweb)
* Fix "sqlfluff fix compatible" rules indenting to much in documentation [#1405](https://github.com/sqlfluff/sqlfluff/pull/1405) [@tunetheweb](https://github.com/tunetheweb)
* Fix documentation SQL highlight error [#1393](https://github.com/sqlfluff/sqlfluff/pull/1393) [@zhongjiajie](https://github.com/zhongjiajie)
* Support TIMESTAMPTZ in TIME ZONE queries for Postgres [#1398](https://github.com/sqlfluff/sqlfluff/pull/1398) [@tunetheweb](https://github.com/tunetheweb)
* Improve datatypes: CHARACTER VARYING for ANSI, and Postgres and also TIMESTAMP AT TIME ZONE for Postgres [#1378](https://github.com/sqlfluff/sqlfluff/pull/1378) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Improve rules L003 and L019 by processing multi-line fixes in one pass. [#1391](https://github.com/sqlfluff/sqlfluff/pull/1391) [@barrywhart](https://github.com/barrywhart)
* Correct codecov badge for Docs website [#1390](https://github.com/sqlfluff/sqlfluff/pull/1390) [@tunetheweb](https://github.com/tunetheweb)
* Change fix to use non-zero exit code if unfixable [#1389](https://github.com/sqlfluff/sqlfluff/pull/1389) [@tunetheweb](https://github.com/tunetheweb)
* Bugfix, frame clauses in window functions were not working [#1381](https://github.com/sqlfluff/sqlfluff/pull/1381) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Handle template and unfixable errors when fixing stdin [#1385](https://github.com/sqlfluff/sqlfluff/pull/1385) [@nolanbconaway](https://github.com/nolanbconaway)
* CREATE, ALTER, DROP SEQUENCE support, with Postgres extensions [#1380](https://github.com/sqlfluff/sqlfluff/pull/1380) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Postgres analyze [#1377](https://github.com/sqlfluff/sqlfluff/pull/1377) [@WittierDinosaur](https://github.com/WittierDinosaur)
* L016: "sqlfluff fix" adds too many newlines [#1382](https://github.com/sqlfluff/sqlfluff/pull/1382) [@barrywhart](https://github.com/barrywhart)
* L003 fix mixes hanging and clean indents [#1383](https://github.com/sqlfluff/sqlfluff/pull/1383) [@barrywhart](https://github.com/barrywhart)
* L034 should not fix inside "INSERT" or "CREATE TABLE AS SELECT" [#1384](https://github.com/sqlfluff/sqlfluff/pull/1384) [@barrywhart](https://github.com/barrywhart)

## [0.6.5] - 2021-09-10

### What’s Changed

This release includes initial support of Transact-SQL (T-SQL), much better Postgres and Snowflake support, improvements to our documentation, 100% coverage for Python code (with a small number of accepted exceptions), along with numerous other bug fixes and improvements.

Many thanks to all the [contributors](https://github.com/sqlfluff/sqlfluff/graphs/contributors) helping to improve SQLFluff!

### Complete list of changes

* Simplify rule L030 and fix recursion bug ([#1376](https://github.com/sqlfluff/sqlfluff/pull/1376)) ([@tunetheweb](https://github.com/tunetheweb)
* Move from CircleCI to GitHub Actions for Continuous Integration ([#1361](https://github.com/sqlfluff/sqlfluff/pull/1361)) ([@tunetheweb](https://github.com/tunetheweb)
* Postgres enhance create index ([#1375](https://github.com/sqlfluff/sqlfluff/pull/1375)) ([@WittierDinosaur](https://github.com/WittierDinosaur)
* Initial support for Transact-SQL (T-SQL) dialect ([#1313](https://github.com/sqlfluff/sqlfluff/pull/1313)) ([@ericmuijs](https://github.com/ericmuijs)
* Handle initial whitespace lines in rule L001 ([#1372](https://github.com/sqlfluff/sqlfluff/pull/1372)) ([@tunetheweb](https://github.com/tunetheweb)
* Postgres Improved DEFAULT column constraint support ([#1373](https://github.com/sqlfluff/sqlfluff/pull/1373)) ([@WittierDinosaur](https://github.com/WittierDinosaur)
* Minor grammar, spelling, and readability fixes ([#1370](https://github.com/sqlfluff/sqlfluff/pull/1370)) ([@WittierDinosaur](https://github.com/Fdawgs)
* Issues 854, 1321: Handle Jinja leading whitespace-only lines ([#1364](https://github.com/sqlfluff/sqlfluff/pull/1364)) ([@barrywhart](https://github.com/barrywhart)
* Enhanced the Postgres grammar for create table ([#1369](https://github.com/sqlfluff/sqlfluff/pull/1369)) ([@WittierDinosaur](https://github.com/WittierDinosaur)
* Added ability to Grant and Revoke Grant to multiple users ([#1367](https://github.com/sqlfluff/sqlfluff/pull/1367)) ([@WittierDinosaur](https://github.com/WittierDinosaur)
* Add BigQuery Parameter Lexing and Parsing ([#1363](https://github.com/sqlfluff/sqlfluff/pull/1363)) ([@rileyrunnoe](https://github.com/rileyrunnoe)
* Rule L030 bugfix ([#1360](https://github.com/sqlfluff/sqlfluff/pull/1360)) ([@WittierDinosaur](https://github.com/WittierDinosaur)
* Add Postgres dialect for COMMENT ON ([#1358](https://github.com/sqlfluff/sqlfluff/pull/1358)) ([@miketheman](https://github.com/miketheman)
* Allow ORDER BY and LIMIT after QUALIFY in BigQuery ([#1362](https://github.com/sqlfluff/sqlfluff/pull/1362)) ([@tunetheweb](https://github.com/tunetheweb)
* Correct CircleCI badge reference ([#1359](https://github.com/sqlfluff/sqlfluff/pull/1359)) [@miketheman](https://github.com/miketheman)
* Minor grammar corrections to documentation ([#1355](https://github.com/sqlfluff/sqlfluff/pull/1355)) [@miketheman](https://github.com/miketheman)
* Pytest coverage exceptions to get us to 100% coverage! ([#1346](https://github.com/sqlfluff/sqlfluff/pull/1346)) [@tunetheweb](https://github.com/tunetheweb)
* Greatly improved Snowflake syntax support ([#1353](https://github.com/sqlfluff/sqlfluff/pull/1353)) [@tunetheweb](https://github.com/tunetheweb)
* Postgres keyword support ([#1347](https://github.com/sqlfluff/sqlfluff/pull/1347)) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Added full support for postgres's ALTER DEFAULT PRIVILEGES. ([#1350](https://github.com/sqlfluff/sqlfluff/pull/1350)) [@creste](https://github.com/creste)
* Show all LintResult in Rule_L020 ([#1348](https://github.com/sqlfluff/sqlfluff/pull/1348)) [@zhongjiajie](https://github.com/zhongjiajie)
* Enhance error message L010 base on configure ([#1351](https://github.com/sqlfluff/sqlfluff/pull/1351)) [@zhongjiajie](https://github.com/zhongjiajie)
* Remove unused variable insert_str ([#1352](https://github.com/sqlfluff/sqlfluff/pull/1352)) [@zhongjiajie](https://github.com/zhongjiajie)
* Pytest coverage exceptions for Core code - part 1 ([#1343](https://github.com/sqlfluff/sqlfluff/pull/1343)) [@tunetheweb](https://github.com/tunetheweb)
* BigQuery: Allow Qualify Clause for UnorderedSelectStatements ([#1341](https://github.com/sqlfluff/sqlfluff/pull/1341)) [@tunetheweb](https://github.com/tunetheweb)
* Postgres "ALTER TABLE" enhancement, and timestamp bug fix ([#1338](https://github.com/sqlfluff/sqlfluff/pull/1338)) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Improve pytest coverage for non-core code ([#1319](https://github.com/sqlfluff/sqlfluff/pull/1319)) [@tunetheweb](https://github.com/tunetheweb)
* Support additional GRANTs in Postgres ([#1339](https://github.com/sqlfluff/sqlfluff/pull/1339)) [@creste](https://github.com/creste)
* Allow optional alias for BigQuery WITH OFFSET ([#1330](https://github.com/sqlfluff/sqlfluff/pull/1330)) [@tunetheweb](https://github.com/tunetheweb)
* Improve function support in Postgres dialect ([#1336](https://github.com/sqlfluff/sqlfluff/pull/1336)) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Using github star instead of watch in docs ([#1337](https://github.com/sqlfluff/sqlfluff/pull/1337)) [@zhongjiajie](https://github.com/zhongjiajie)
* Add unittest for rules docstring ([#1335](https://github.com/sqlfluff/sqlfluff/pull/1335)) [@zhongjiajie](https://github.com/zhongjiajie)
* Bugfix PR, fixes issue [#1333](https://github.com/sqlfluff/sqlfluff/issues/#1333), wherein test___main___help() defaults to your default Python installation ([#1334](https://github.com/sqlfluff/sqlfluff/pull/1334)) [@WittierDinosaur](https://github.com/WittierDinosaur)
* Improve wording of L007 now the before/after is configurable ([#1325](https://github.com/sqlfluff/sqlfluff/pull/1325)) [@tunetheweb](https://github.com/tunetheweb)
* Fix a couple of small issues with CI jobs ([#1326](https://github.com/sqlfluff/sqlfluff/pull/1326)) [@tunetheweb](https://github.com/tunetheweb)
* Add updated sqlfluff graphics and source. ([#1315](https://github.com/sqlfluff/sqlfluff/pull/1315)) [@alanmcruickshank](https://github.com/alanmcruickshank)
* Issue 1277: Enforce that YML test files are computer generated and not edited ([#1279](https://github.com/sqlfluff/sqlfluff/pull/1279)) [@barrywhart](https://github.com/barrywhart)
* Fix typo in README ([#1320](https://github.com/sqlfluff/sqlfluff/pull/1320)) [@tunetheweb](https://github.com/tunetheweb)
* Fix link in README ([#1316](https://github.com/sqlfluff/sqlfluff/pull/1316)) [@jmks](https://github.com/jmks)
* Update documentation to make the project more discoverable ([#1311](https://github.com/sqlfluff/sqlfluff/pull/1311)) [@tunetheweb](https://github.com/tunetheweb)
* Show latest version number on unsupported Python error message ([#1307](https://github.com/sqlfluff/sqlfluff/pull/1307)) [@zhongjiajie](https://github.com/zhongjiajie)
* Fix typo in github PR template ([#1308](https://github.com/sqlfluff/sqlfluff/pull/1308)) [@zhongjiajie](https://github.com/zhongjiajie)

## [0.6.4] - 2021-08-20

### Added
* Added support for empty WINDOWS specifications ([#1293](https://github.com/sqlfluff/sqlfluff/pull/1293)) [@matthieucan](https://github.com/matthieucan)
* Added auto release drafter ([#1287](https://github.com/sqlfluff/sqlfluff/pull/1287)) [@tunetheweb](https://github.com/tunetheweb)

### Changed
* Fix typo in the in the wild page ([#1285](https://github.com/sqlfluff/sqlfluff/pull/1285)) [@tunetheweb](https://github.com/tunetheweb)
* Fix spacing issue for BigQuery UNNEST statement for rules L003 and L025 ([#1303](https://github.com/sqlfluff/sqlfluff/pull/1303)) [@tunetheweb](https://github.com/tunetheweb)
* Update GitHub templates ([#1297](https://github.com/sqlfluff/sqlfluff/pull/1297)) [@tunetheweb](https://github.com/tunetheweb)
* Allow BigQuery UDF with triple quoted bodies to pass rule L048 ([#1300](https://github.com/sqlfluff/sqlfluff/pull/1300)) [@tunetheweb](https://github.com/tunetheweb)
* Add Parameterless Functions and more function names support to BigQuery ([#1299](https://github.com/sqlfluff/sqlfluff/pull/1299)) [@tunetheweb](https://github.com/tunetheweb)
* Add release drafter ([#1295](https://github.com/sqlfluff/sqlfluff/pull/1295)) [@tunetheweb](https://github.com/tunetheweb)
* Support empty OVER() clause in Window Specification ([#1294](https://github.com/sqlfluff/sqlfluff/pull/1294)) [@tunetheweb](https://github.com/tunetheweb)
* Fix typo on the In the Wild page ([#1285](https://github.com/sqlfluff/sqlfluff/pull/1285)) [@tunetheweb](https://github.com/tunetheweb)

## [0.6.3] - 2021-08-16
### Added

- Support for primary index name, collect stats improvement, COMMENT statement for teradata dialect [#1232](https://github.com/sqlfluff/sqlfluff/issues/1232)
- Support config for L007 to prefer end of line operators [#1261](https://github.com/sqlfluff/sqlfluff/issues/1261)
- Support for DETERMINISTIC user defined functions in BigQuery dialect [#1251](https://github.com/sqlfluff/sqlfluff/issues/1251)
- Support more identifiers in BigQuery dialect [#1253](https://github.com/sqlfluff/sqlfluff/issues/1253)
- Support function member field references in BigQuery dialect [#1255](https://github.com/sqlfluff/sqlfluff/issues/1255)
- Support alternative indentation for USING and ON clauses [#1250](https://github.com/sqlfluff/sqlfluff/issues/1250)
- Support COUNT(0) preference over COUNT(*) or COUNT(1) [#1260](https://github.com/sqlfluff/sqlfluff/issues/1260)
- Support for BigQuery "CREATE table OPTIONS ( description = 'desc' )" [#1205](https://github.com/sqlfluff/sqlfluff/issues/1205)
- Support wildcard member field references in BigQuery dialect [#1269](https://github.com/sqlfluff/sqlfluff/issues/1269)
- Support ARRAYS of STRUCTs in BigQuery dialect [#1271](https://github.com/sqlfluff/sqlfluff/issues/1271)
- Support fields of field references in BigQuery dialect [#1276](https://github.com/sqlfluff/sqlfluff/issues/1276)
- Support OFFSET and ORDINAL clauses of Array Functions in BigQuery dialect [#1171](https://github.com/sqlfluff/sqlfluff/issues/1171)
- Added check for generated YML files [#1277](https://github.com/sqlfluff/sqlfluff/issues/1277)
- Support QUALIFY to BigQuery dialect [#1242](https://github.com/sqlfluff/sqlfluff/issues/1242)

### Changed

- Fix comma removed by L019 [#939](https://github.com/sqlfluff/sqlfluff/issues/939)
- Update L019 (leading/trailng comma rule) so it doesn't run on unparsable code.
- The `--nocolor` command-line option should suppress emoji output [#1246](https://github.com/sqlfluff/sqlfluff/issues/1246)
- Added HTTP Archive to the [In The Wild page](https://docs.sqlfluff.com/en/stable/inthewild.html)

## [0.6.2] - 2021-07-22
### Added

- Support for looping statements (loop, while, repeat) and supporting statements to mysql dialect [#1180](https://github.com/sqlfluff/sqlfluff/issues/1180)

### Changed

- Added dbt 0.20.* to the default test suite.
- Updated manifest loading in dbt 0.20.* to use the new `ManifestLoader` [#1220](https://github.com/sqlfluff/sqlfluff/pull/1220)
- Handle newlines in rule list configuration in .sqlfluff [#1215](https://github.com/sqlfluff/sqlfluff/issues/1215)
- Fix looping interaction between L008 and L030 [#1207](https://github.com/sqlfluff/sqlfluff/issues/1207)

## [0.6.1] - 2021-07-16
### Added

- Linting output now supports GitHub Actions [#1190](https://github.com/sqlfluff/sqlfluff/issues/1190)
- Support for QUALIFY syntax specific to teradata dialect [#1184](https://github.com/sqlfluff/sqlfluff/issues/1184)
- Support for TRUNCATE statement [#1194](https://github.com/sqlfluff/sqlfluff/pull/1194)
- Support for prepared statement syntaxes specific to mysql dialect [#1147](https://github.com/sqlfluff/sqlfluff/issues/1147)
- Support for GET DIAGNOSTICS statement syntax specific to mysql dialect [#1148](https://github.com/sqlfluff/sqlfluff/issues/1148)
- Support for cursor syntax specific to mysql dialect [#1145](https://github.com/sqlfluff/sqlfluff/issues/1145)
- Support sequential shorthand casts [#1178](https://github.com/sqlfluff/sqlfluff/pull/1178)
- Support for select statement syntax specific to mysql dialect [#1175](https://github.com/sqlfluff/sqlfluff/issues/1175)
- Support for the CALL statement for the mysql dialect [#1144](https://github.com/sqlfluff/sqlfluff/issues/1144)
- Support for OVERLAPS predicate [#1091](https://github.com/sqlfluff/sqlfluff/issues/1091)
- Support for the CREATE/DROP PROCEDURE statement for the mysql dialect [#901](https://github.com/sqlfluff/sqlfluff/issues/901)
- Specific allowed/required syntaxes for CREATE/DROP FUNCTION within the mysql dialect [#901](https://github.com/sqlfluff/sqlfluff/issues/901)
- Support for DECLARE statement for the mysql dialect [#1140](https://github.com/sqlfluff/sqlfluff/issues/1140)
- Support for the IF-THEN-ELSEIF-ELSE syntax for the mysql dialect [#1140](https://github.com/sqlfluff/sqlfluff/issues/1140)
- Support for the DEFINER syntax for the mysql dialect [#1131](https://github.com/sqlfluff/sqlfluff/issues/1131)
- Preserve existing file encoding in the "fix" command. Partially addresses [#654](https://github.com/sqlfluff/sqlfluff/issues/654)
- Support for DECLARE and SET variable syntax for the BigQuery dialect [#1127](https://github.com/sqlfluff/sqlfluff/issues/1127)
- Support for ALTER TASK statement on Snowflake [#1211](https://github.com/sqlfluff/sqlfluff/pull/1211)

### Changed

- Fix runtime error in diff-cover plugin caused by new diff-cover release 6.1.0 [#1195](https://github.com/sqlfluff/sqlfluff/pull/1195)
- Resolved an issue with the snowflake dialect where backslash escaped single
  quoted strings led to fatal lexing errors [#1200](https://github.com/sqlfluff/sqlfluff/pull/1200)

### Contributors

- [@GitHub-Username](Link to GitHub profile) ([#PR-Number](Link to PR))
- [@dflss](https://github.com/dflss) ([#1154](https://github.com/sqlfluff/sqlfluff/pull/1154))
- [@barrywhart](https://github.com/barrywhart) ([#1177](https://github.com/sqlfluff/sqlfluff/pull/1177), [#1195](https://github.com/sqlfluff/sqlfluff/pull/1195))
- [@niallrees](https://github.com/niallrees) ([#1178](https://github.com/sqlfluff/sqlfluff/pull/1178))
- [@barnabyshearer](https://github.com/barnabyshearer) ([#1194](https://github.com/sqlfluff/sqlfluff/pull/1194))
- [@silverbullettruck2001](https://github.com/silverbullettruck2001) ([#1141](https://github.com/sqlfluff/sqlfluff/pull/1141), [#1159](https://github.com/sqlfluff/sqlfluff/pull/1159), [#1161](https://github.com/sqlfluff/sqlfluff/pull/1161), [#1176](https://github.com/sqlfluff/sqlfluff/pull/1176), [#1179](https://github.com/sqlfluff/sqlfluff/pull/1179), [#1181](https://github.com/sqlfluff/sqlfluff/pull/1181), [#1193](https://github.com/sqlfluff/sqlfluff/pull/1193), [#1203](https://github.com/sqlfluff/sqlfluff/pull/1203))

## [0.6.0] - 2021-06-06

### Added

- Respect XDG base dirs on Mac OS ([#889](https://github.com/sqlfluff/sqlfluff/issues/889)).
- Added support for additional delimiters by creating a new DelimiterSegment in the
  ANSI dialect which defaults to the semicolon, but allows it to be more intuitive
  when overridden in a specific child dialect (mysql) [#901](https://github.com/sqlfluff/sqlfluff/issues/901))
- Added support for the DELIMITER statement in the mysql dialect [#901](https://github.com/sqlfluff/sqlfluff/issues/901))
- Added support for additional delimiters by creating a new DelimiterSegment in the
  ANSI dialect which defaults to the semicolon, but allows it to be more intuitive
  when overridden in a specific child dialect (mysql) [#901](https://github.com/sqlfluff/sqlfluff/issues/901))
- Added support for function as a default column value [#849](https://github.com/sqlfluff/sqlfluff/issues/849).
- Add an `--include-metas` option for parse output to show the meta
  segments in the parse tree.
- Allow CREATE FUNCTION syntax without arguments [@bolajiwahab](https://github.com/bolajiwahab) [#1063](https://github.com/sqlfluff/sqlfluff/pull/1063).
- Added support for the CREATE/DROP PROCEDURE statement for the mysql dialect [#901](https://github.com/sqlfluff/sqlfluff/issues/901))
- Added specific allowed/required syntaxes for CREATE/DROP FUNCTION within the mysql dialect [#901](https://github.com/sqlfluff/sqlfluff/issues/901))
- Now possible to run sqlfluff commands outside the project root when using the dbt templater.

### Changed

- Renamed --parallel CLI argument to --processes to be more accurate.
- L034 now ignores select statements which contain macros.
- L034 now ignores select statements part of a set expression, most commonly a union.
- Fix bug [#1082](https://github.com/sqlfluff/sqlfluff/issues/1082), adding
  support for BigQuery `select as struct '1' as bb, 2 as aa` syntax.
- Rationalisation of the placement of meta segments within templated
  queries to support more reliable indentation. This includes prioritising
  _longer_ invariant sections first and then dropping any shorter ones
  which then are relatively out of place.
- Additional logging within the lexer and templater engines.
- Allow meta segments to parse within `Delimited` grammars which otherwise
  don't allow gaps. This is facilitated through an optional argument to
  `trim_non_code_segments`.
- Fix bug [#1079](https://github.com/sqlfluff/sqlfluff/issues/1079), addressing
  issues with L025 and L026 with BigQuery column references involving `STRUCT`.
- [#1080](https://github.com/sqlfluff/sqlfluff/issues/1080) Add
  SET SCHEMA and DROP SCHEMA support to ANSI dialect.

### Contributors

- [@bolajiwahab](https://github.com/bolajiwahab) ([#1063](https://github.com/sqlfluff/sqlfluff/pull/1063))
- [@silverbullettruck2001](https://github.com/silverbullettruck2001) ([#1126](https://github.com/sqlfluff/sqlfluff/pull/1126), [#1099](https://github.com/sqlfluff/sqlfluff/pull/1099), [#1141](https://github.com/sqlfluff/sqlfluff/pull/1141))

## [0.6.0a2] - 2021-05-27

### Changed

- Better exception handling for the simple parsing API (`sqlfluff.parse`)
  which now raises an exception which holds all potential parsing issues
  and prints nicely with more than one issue.
- Fix bug [#1037](https://github.com/sqlfluff/sqlfluff/issues/1037), in which fix
  logging had been sent to stdout when reading data from stdin.
- Add a little bit of fun on CLI exit 🎉!
- Disabled models in the dbt templater are now skipped entirely rather than
  returning an untemplated file.
- Add a changelog check to SQLFluff continuous integration.
- Fix bug [#1083](https://github.com/sqlfluff/sqlfluff/issues/1083), adding
  support for BigQuery named function arguments, used with functions such as
  [ST_GEOGFROMGEOJSON()](https://cloud.google.com/bigquery/docs/reference/standard-sql/geography_functions#st_geogfromgeojson)
- Update documentation links to sqlfluff-online.

## [0.6.0a1] - 2021-05-15

### Added

- Lint and fix parallelism using `--parallel` CLI argument
- Fix [1051](https://github.com/sqlfluff/sqlfluff/issues/1051), adding support
  for bitwise operators `&`, `|`, `^`, `<<`, `>>`

## [0.5.6] - 2021-05-14

- Bugfix release for an issue in `L016` introduced in `0.5.4`.
- Fix for `L016` issue where `DISTINCT` keywords were mangled during
  fixing [#1024](https://github.com/sqlfluff/sqlfluff/issues/1024).

## [0.5.5] - 2021-05-13

- Bugfix release for an off-by-one error introduced in L016 as part of `0.5.4`.

## [0.5.4] - 2021-05-12

### Added

- Parsing of Postgres dollar quoted literals.
- Parsing of Postgres filter grammar.
- Parsing of "ALTER DEFAULT PRIVILEGES" Postgres statement.
- Parsing of Postgres non-explicit role granting and function execution.
- Early failing on fatal dbt templater fails.

### Changed

- Big rewrite of the lexer, segments and position markers for simplicity
  and to support future parallelism work.
- Fix to L036 which previously mangled whitespace.

## [0.5.3] - 2021-05-04

### Added

- [`L009`](https://docs.sqlfluff.com/en/stable/rules.html#sqlfluff.core.rules.Rule_L009) can now be enforced when `templater = dbt`.
- Parsing of `EXPLAIN`, `USE` statements.
- Parsing of `ALTER TABLE x RENAME TO y` syntax.
- Parsing of `ALTER SESSION` in snowflake.
- Parsing of numeric literals with exponents.
- Added rule codes to diff_cover output.

### Changed

- Fix `templater = dbt` L009 bug [#861](https://github.com/sqlfluff/sqlfluff/issues/861) where:
  - `sqlfluff lint` would incorrectly always return `L009 | Files must end with a trailing newline.`
  - `sqlfluff fix` would remove trailing newlines when `exclude_rules = L009`.
- Fix bug with BigQuery comparison operators.
- Fix recursion bug with L045.
- Fix tuple index bug with L016.
- Fix mange coalecse bug with L043.
- Fix Jinja templating error with _UnboundLocalError_.
- Improve array parsing.
- Simplify bracket parsing.
- Speed up L010 with caching capitalisation policy.
- Output of `sqlfluff dialects` is now sorted.
- Handle disabled `dbt` models.

## [0.5.2] - 2021-04-11

### Changed

- Fix false positive in L045 when CTE used in WHERE clause ([#944](https://github.com/sqlfluff/sqlfluff/issues/944))
- Logging and readout now includes more detail and a notification of dbt compilation.
- Fix bug in L048 which flagged adjoining commas as failures.
- Fix bug in L019 with inline comments.
- Fix bug in L036 with multiple newlines.
- Skip disabled dbt models. ([#931](https://github.com/sqlfluff/sqlfluff/issues/931)).
- Support "USE" statement in ANSI ([#902](https://github.com/sqlfluff/sqlfluff/issues/902)).
- Parse explain statement ([#893](https://github.com/sqlfluff/sqlfluff/issues/893)).

## [0.5.1] - 2021-04-09

### Changed

- Parsing improvements around optional brackets.
- Better parsing of set operators (like `UNION`) and how they interact with
  `ORDER BY` clauses.
- Support for comparison operators like `~`.
- Fix parsing of snowflake `SAMPLE` syntax.
- Fix recursion issues in L044.
- `SPACE` keyword now has no special meaning in the postgres dialect.

## [0.5.0] - 2021-04-05

### Added

- `pascal` (PascalCase) `capitalisation_policy` option for L014 (unquoted identifiers)
- `only_aliases` configuration option for L014 (unquoted identifiers)
- Dialects now have more advanced dependency options to allow less repetition
  between related dialects. The methods `get_segment` and `get_grammar` can be
  used on unexpanded grammars to access elements of the parent grammars.
  The `copy` method on grammars can be used to copy with alterations.
- Rule L046 to line whitespace within jinja tags.
- Enable and Disable syntax for [ignoring violations from ranges of lines](https://docs.sqlfluff.com/en/latest/configuration.html#ignoring-line-ranges).

### Changed

- Renamed the BaseCrawler class to BaseRule. This is the base class for all
  rules. This is a breaking change for any custom rules that have been added
  via plugins or by forking the SQLFluff repo.
- Renamed `sqlfluff.rules()` to `sqlfluff.list_rules()` and `sqlfluff.dialects()`
  to `sqlfluff.list_dialects()` due to naming conflicts with the now separate
  `sqlfluff.dialects` module.
- Extracted dialect definitions from the `sqlfluff.core` module so that each
  dialect is better isolated from each other. This also allows more focused
  testing and the potential for dialect plugins in future. Dialects are now
  only imported as needed at runtime. All dialects should now be accessed
  using the selector methods in `sqlfluff.core.dialects` rather than importing
  from `sqlfluff.dialects` directly.
- Add support for `ALTER USER` commands in Snowflake dialect.
- Added describe statement to ANSI dialect
- Renamed `capitalisation_policy` to `extended_capitalisation_policy` for L014
  to reflect the fact that it now accepts more options (`pascal`) than regular
  `capitalisation_policy` still used by L010 and others.
- Replaced `only_aliases` config with `unquoted_identifiers_policy` and added
  it to rule L014 in addition to L029.
- Parse structure of `FROM` clauses to better represent nested joins and table
  functions.
- Parse structure of expressions to avoid unnecessary nesting and overly
  recursive method calls.

## [0.4.1] - 2021-02-25

### Added

- Initial architecture for rule plugins to allow custom rules. This
  initial release should be considered _beta_ until the release of
  0.5.0.
- Add tests for dbt 0.19.0.
- General increased parsing coverage.
- Added some missing Postgres syntax elements.
- Added some basic introspection API elements to output what dialects
  and rules are available for use within the API.

### Changed

- Fix several Snowflake parsing bugs.
- Refactor from clause to handle flattens after joins.
- Fix .get_table_references() in Snowflake dialect.
- Macros defined within the .sqlfluff config will take precedence over the macros defined in the
  path that is defined with config value `sqlfluff:templater:jinja:load_macros_from_path`.
- Fix Snowflake indent parsing.
- Fixed incorrect parsing of syntax-like elements in comments.
- Altered parsing of `NULL` keywords, so parse as Literals where
  appropriate.
- Fixed bug in expression parsing leading to recursion errors.

## [0.4.0] - 2021-02-14

### Added

- Public API to enable people to import `sqlfluff` as a python module
  and call `parse`, `lint` and `fix` within their own projects. See
  [the docs](https://docs.sqlfluff.com/en/latest/api.html) for more
  information. ([#501](https://github.com/sqlfluff/sqlfluff/pull/501))
- The ability to use `dbt` as a templating engine directly allowing
  richer and more accurate linting around `dbt` macros (and packages
  related to `dbt`). For more info see [the docs](https://docs.sqlfluff.com/en/latest/configuration.html#dbt-project-configuration). ([#508](https://github.com/sqlfluff/sqlfluff/pull/508))
- Support for modulo (`%`) operator. ([#447](https://github.com/sqlfluff/sqlfluff/pull/447))
- A limit in the internal fix routines to catch any infinite loops. ([#494](https://github.com/sqlfluff/sqlfluff/pull/494))
- Added the `.is_type()` method on segments to more intelligently
  deal with type matching in rules when inheritance is at play.
- Added the ability for the user to add their own rules when interacting
  with the `Linter` directly using `user_rules`.
- Added L034 'Fields should be stated before aggregates / window functions' per
  [dbt coding convenventions](https://github.com/fishtown-analytics/corp/blob/master/dbt_coding_conventions.md#sql-style-guide.) ([#495](https://github.com/sqlfluff/sqlfluff/pull/495))
- Templating tags, such as `{{ variables }}`, `{# comments #}` and
  `{% loops %}` (in jinja) now have placeholders in the parsed
  structure. Rule L003 (indentation), also now respects these
  placeholders so that their indentation is linted accordingly.
  For loop or block tags, they also generate an `Indent` and
  `Dedent` tag accordingly (which can be enabled or disabled)
  with a configuration value so that indentation around these
  functions can be linted accordingly. ([#541](https://github.com/sqlfluff/sqlfluff/pull/541))
- MyPy type linting into a large proportion of the core library. ([#526](https://github.com/sqlfluff/sqlfluff/pull/526), [#580](https://github.com/sqlfluff/sqlfluff/pull/580))
- Config values specific to a file can now be defined using a comment
  line starting with `-- sqlfluff:`. ([#541](https://github.com/sqlfluff/sqlfluff/pull/541))
- Added documentation for `--noqa:` use in rules. ([#552](https://github.com/sqlfluff/sqlfluff/pull/552))
- Added `pre-commit` hooks for `lint` and `fix`. ([#576](https://github.com/sqlfluff/sqlfluff/pull/576))
- Added a fix routine for Rule L019 (comma placement). ([#575](https://github.com/sqlfluff/sqlfluff/pull/575))
- Added Rule L031 to enforce "avoid using alias in the `FROM`/`JOIN` clauses" from the `dbt` coding conventions. ([#473](https://github.com/sqlfluff/sqlfluff/pull/473), [#479](https://github.com/sqlfluff/sqlfluff/pull/479))
- Added Rule L032 to enforce "do not use `USING`" from the `dbt` coding conventions. ([#487](https://github.com/sqlfluff/sqlfluff/pull/487))
- Added Rule L033 to enforce "prefer `UNION ALL` to `UNION *`" from the `dbt` coding conventions. ([#489](https://github.com/sqlfluff/sqlfluff/pull/489))
- Added Rule L034 to enforce "fields should be stated before aggregate/window functions" from the `dbt` coding conventions. ([#495](https://github.com/sqlfluff/sqlfluff/pull/495))
- Added Rule L038 to forbid (or require) trailing commas in select clauses. ([#362](https://github.com/sqlfluff/sqlfluff/pull/752))
- Added Rule L039 to lint unnecessary whitespace between elements. ([#502](https://github.com/sqlfluff/sqlfluff/pull/753))
- Added a fix routine for L015. ([#732](https://github.com/sqlfluff/sqlfluff/pull/732))
- Added a fix routine for L025. ([#404](https://github.com/sqlfluff/sqlfluff/pull/741))
- Adopted the `black` coding style. ([#485](https://github.com/sqlfluff/sqlfluff/pull/485))
- Added validation and documentation for rule configuration options. ([#462](https://github.com/sqlfluff/sqlfluff/pull/462))
- Added documentation for which rules are fixable. ([#594](https://github.com/sqlfluff/sqlfluff/pull/594))
- Added `EPOCH` keyword for postgres dialect. ([#522](https://github.com/sqlfluff/sqlfluff/pull/522))
- Added column index identifier in snowflake dialect. ([#458](https://github.com/sqlfluff/sqlfluff/pull/458))
- Added `USE` statement to the snowflake dialect. ([#537](https://github.com/sqlfluff/sqlfluff/pull/537))
- Added `CODE_OF_CONDUCT` to the project. ([#471](https://github.com/sqlfluff/sqlfluff/pull/471))
- Added `ISNULL` and `NOTNULL` keywords to ansi dialect. ([#441](https://github.com/sqlfluff/sqlfluff/pull/441))
- Added support for python 3.9. ([#482](https://github.com/sqlfluff/sqlfluff/pull/482))
- Added `requirements_dev.txt` for local testing/linting. ([#500](https://github.com/sqlfluff/sqlfluff/pull/500))
- Added CLI option `--disregard-sqlfluffignores` to allow direct linting of files in the `.sqlfluffignore`. ([#486](https://github.com/sqlfluff/sqlfluff/pull/486))
- Added `dbt` `incremental` macro. ([#363](https://github.com/sqlfluff/sqlfluff/pull/363))
- Added links to cockroachlabs expression grammars in ansi dialect. ([#592](https://github.com/sqlfluff/sqlfluff/pull/592))
- Added favicon to the docs website. ([#589](https://github.com/sqlfluff/sqlfluff/pull/589))
- Added `CREATE FUNCTION` syntax for postgres and for bigquery. ([#325](https://github.com/sqlfluff/sqlfluff/pull/325))
- Added `CREATE INDEX` and `DROP INDEX` for mysql. ([#740](https://github.com/sqlfluff/sqlfluff/pull/748))
- Added `IGNORE NULLS`, `RESPECT NULLS`, `GENERATE_DATE_ARRAY` and
  `GENERATE_TIMESTAMP_ARRAY` for bigquery. (
  [#667](https://github.com/sqlfluff/sqlfluff/pull/727),
  [#527](https://github.com/sqlfluff/sqlfluff/pull/726))
- Added `CREATE` and `CREATE ... CLONE` for snowflake. ([#539](https://github.com/sqlfluff/sqlfluff/pull/670))
- Added support for EXASOL. ([#684](https://github.com/sqlfluff/sqlfluff/pull/684))

### Changed

- Fixed parsing of semi-structured objects in the snowflake of dialects
  with whitespace gaps. [#634](https://github.com/sqlfluff/sqlfluff/issues/635)
- Handle internal errors elegantly, reporting the stacktrace and the
  error-surfacing file. [#632](https://github.com/sqlfluff/sqlfluff/pull/632)
- Improve message for when an automatic fix is not available for L004. [#633](https://github.com/sqlfluff/sqlfluff/issues/633)
- Linting errors raised on templated sections are now ignored by default
  and added a configuration value to show them. ([#713](https://github.com/sqlfluff/sqlfluff/pull/745))
- Big refactor of logging internally. `Linter` is now decoupled from
  logging so that it can be imported directly by subprojects without
  needing to worry about weird output or without the log handing getting
  in the way of your project. ([#460](https://github.com/sqlfluff/sqlfluff/pull/460))
- Linting errors in the final file are now reported with their position
  in the source file rather than in the templated file. This means
  when using sqlfluff as a plugabble library within an IDE, the
  references match the file which is being edited. ([#541](https://github.com/sqlfluff/sqlfluff/pull/541))
- Created new Github Organisation (https://github.com/sqlfluff) and
  migrated from https://github.com/alanmcruickshank/sqlfluff to
  https://github.com/sqlfluff/sqlfluff. ([#444](https://github.com/sqlfluff/sqlfluff/issues/444))
- Changed the handling of `*` and `a.b.*` expressions to have their
  own expressions. Any dependencies on this structure downstream
  will be broken. This also fixes the linting of both kinds of expressions
  with regard to L013 and L025. ([#454](https://github.com/sqlfluff/sqlfluff/pull/454))
- Refactor of L022 to handle poorly formatted CTEs better. ([#494](https://github.com/sqlfluff/sqlfluff/pull/494))
- Restriction of L017 to only fix when it would delete whitespace or
  newlines. ([#598](https://github.com/sqlfluff/sqlfluff/pull/756))
- Added a configuration value to L016 to optionally ignore lines
  containing only comments. ([#299](https://github.com/sqlfluff/sqlfluff/pull/751))
- Internally added an `EphemeralSegment` to aid with parsing efficiency
  without altering the end structure of the query. ([#491](https://github.com/sqlfluff/sqlfluff/pull/491))
- Split `ObjectReference` into `ColumnReference` and `TableReference`
  for more useful API access to the underlying structure. ([#504](https://github.com/sqlfluff/sqlfluff/pull/504))
- `KeywordSegment` and the new `SymbolSegment` both now inherit
  from `_ProtoKeywordSegment` which allows symbols to match in a very
  similar way to keywords without later appearing with the `type` of
  `keyword`. ([#504](https://github.com/sqlfluff/sqlfluff/pull/504))
- Introduced the `Parser` class to parse a lexed query rather than
  relying on users to instantiate a `FileSegment` directly. As a result
  the `FileSegment` has been moved from the core parser directly into
  the dialects. Users can refer to it via the `get_root_segment()`
  method of a dialect. ([#510](https://github.com/sqlfluff/sqlfluff/pull/510))
- Several performance improvements through removing unused functionality,
  sensible caching and optimising loops within functions. ([#526](https://github.com/sqlfluff/sqlfluff/pull/526))
- Split up rule tests into separate `yml` files. ([#553](https://github.com/sqlfluff/sqlfluff/pull/553))
- Allow escaped quotes in strings. ([#557](https://github.com/sqlfluff/sqlfluff/pull/557))
- Fixed `ESCAPE` parsing in `LIKE` clause. ([#566](https://github.com/sqlfluff/sqlfluff/pull/566))
- Fixed parsing of complex `BETWEEN` statements. ([#498](https://github.com/sqlfluff/sqlfluff/pull/498))
- Fixed BigQuery `EXCEPT` clause parsing. ([#472](https://github.com/sqlfluff/sqlfluff/pull/472))
- Fixed Rule L022 to respect leading comma configuration. ([#455](https://github.com/sqlfluff/sqlfluff/pull/455))
- Improved instructions on adding a virtual environment in the `README`. ([#457](https://github.com/sqlfluff/sqlfluff/pull/457))
- Improved documentation for passing CLI defaults in `.sqlfluff`. ([#452](https://github.com/sqlfluff/sqlfluff/pull/452))
- Fix bug with templated blocks + `capitalisation_policy = lower`. ([#477](https://github.com/sqlfluff/sqlfluff/pull/477))
- Fix array accessors in snowflake dialect. ([#442](https://github.com/sqlfluff/sqlfluff/pull/442))
- Color `logging` warnings red. ([#497](https://github.com/sqlfluff/sqlfluff/pull/497))
- Allow whitespace before a shorthand cast. ([#544](https://github.com/sqlfluff/sqlfluff/pull/544))
- Silenced warnings when fixing from stdin. ([#522](https://github.com/sqlfluff/sqlfluff/pull/522))
- Allow an underscore as the first char in a semi structured element key. ([#596](https://github.com/sqlfluff/sqlfluff/pull/596))
- Fix PostFunctionGrammar in the Snowflake dialect which was causing strange behaviour in L012. ([#619](https://github.com/sqlfluff/sqlfluff/pull/619/files))
- `Bracketed` segment now obtains its brackets directly from the dialect
  using a set named `bracket_pairs`. This now enables better configuration
  of brackets between dialects. ([#325](https://github.com/sqlfluff/sqlfluff/pull/325))

### Removed

- Dropped support for python 3.5. ([#482](https://github.com/sqlfluff/sqlfluff/pull/482))
- From the CLI, the `--no-safety` option has been removed, the default
  is now that all enabled rules will be fixed. ([#583](https://github.com/sqlfluff/sqlfluff/pull/583))
- Removed `BaseSegment.grammar`, `BaseSegment._match_grammar()` and
  `BaseSegment._parse_grammar()` instead preferring references directly
  to `BaseSegment.match_grammar` and `BaseSegment.parse_grammar`. ([#509](https://github.com/sqlfluff/sqlfluff/pull/509))
- Removed `EmptySegmentGrammar` and replaced with better non-code handling
  in the `FileSegment` itself. ([#509](https://github.com/sqlfluff/sqlfluff/pull/509))
- Remove the `ContainsOnly` grammar as it remained only as an anti-pattern. ([#509](https://github.com/sqlfluff/sqlfluff/pull/509))
- Removed the `expected_string()` functionality from grammars and segments ([#509](https://github.com/sqlfluff/sqlfluff/pull/509))
  as it was poorly supported.
- Removed `BaseSegment.as_optional()` as now this functionality happens
  mostly in grammars (including `Ref`). ([#509](https://github.com/sqlfluff/sqlfluff/pull/509))
- Removed `ColumnExpressionSegment` in favour of `ColumnReference`. ([#512](https://github.com/sqlfluff/sqlfluff/pull/512))
- Removed the `LambdaSegment` feature, instead replacing with an internal
  to the grammar module called `NonCodeMatcher`. ([#512](https://github.com/sqlfluff/sqlfluff/pull/512))
- Case sensitivity as a feature for segment matching has been removed as
  not required for existing dialects. ([#517](https://github.com/sqlfluff/sqlfluff/pull/517))
- Dependency on `difflib` or `cdifflib`, by relying on source mapping
  instead to apply fixes. ([#541](https://github.com/sqlfluff/sqlfluff/pull/541))

## [0.3.6] - 2020-09-24

### Added

- `sqlfluff dialects` command to get a readout of available
  dialects [+ associated docs].
- More helpful error messages when trying to run in Python2.
- Window functions now parse with `IGNORE`/`RESPECT` `NULLS`.
- Parsing of `current_timestamp` and similar functions. Thanks [@dmateusp](https://github.com/dmateusp).
- Snowflake `QUALIFY` clause.

### Changed

- Respect user config directories. Thanks [@sethwoodworth](https://github.com/sethwoodworth).
- Fix incorrect reporting of L013 with `*`. Thanks [@dmateusp](https://github.com/dmateusp).
- Fix incorrect reporting of L027 with column aliases. Thanks [@pwildenhain](https://github.com/pwildenhain).
- Simplification of application of fixes and correction of
  a case where fixes could be depleted. Thanks [@NiallRees](https://github.com/NiallRees).
- Fix functions with a similar structure to `SUBSTRING`.
- Refactor BigQuery `REPLACE` and `EXCEPT` clauses.
- Bigquery date parts corrected.
- Snowflake array accessors.
- Psotgres `NOTNULL` and `ISNULL`.
- Bugfix in snowflake for keywords used in semistructured
  queries.
- Nested `WITH` statements now parse.
- Performance improvements in the `fix` command.
- Numeric literals starting with a decimal now parse.
- Refactor the jinja templater.

## [0.3.5] - 2020-08-03

### Added

- Patterns and Anti-patterns in documentation. Thanks [@flpezet](https://github.com/flpezet).
- Functions in `GROUP BY`. Thanks [@flpezet](https://github.com/flpezet).

### Changed

- Deep bugfixes in the parser to handle simple matching better for a few
  edge cases. Also added some logging deeper in the parser.
- Added in the `SelectableGrammar` and some related segments to make it
  easier to refer to _select-like_ things in other grammars.
- Fixes to `CASE` statement parsing. Thanks [@azhard](https://github.com/azhard).
- Fix to snowflake `SAMPLE` implementation. Thanks [@rkm3](https://github.com/rkm3).
- Numerous docs fixes. Thanks [@SimonStJG](https://github.com/SimonStJG),
  [@flpezet](https://github.com/flpezet), [@s-pace](https://github.com/s-pace),
  [@nolanbconaway](https://github.com/nolanbconaway).

## [0.3.4] - 2020-05-13

### Changed

- Implementation of the bigquery `CREATE MODEL` syntax. Thanks [@barrywhart](https://github.com/barrywhart).
- Bugfixes for:
  - Edge cases for L006
  - False alarms on L025
  - `ORDER BY x NULLS FIRST|LAST`
  - `FOR` keyword in bigquery `SYSTEM_TIME` syntax.

## [0.3.3] - 2020-05-11

### Added

- Added the `--nofail` option to `parse` and `lint` commands to assist
  rollout.
- Added the `--version` option to complement the `version` option already
  available on the cli.
- Parsing for `ALTER TABLE`.
- Warning for unset dialects when getting parsing errors.
- Configurable line lengths for output.

## [0.3.2] - 2020-05-08

### Added

- Support for the Teradata dialect. Thanks [@Katzmann1983](https://github.com/Katzmann1983)!
- A much more detailed getting started guide in the docs.
- For the `parse` command, added the `--profiler` and `--bench` options
  to help debugging performance issues.
- Support for the `do` command in the jinja templater.
- Proper parsing of the concatenate operator (`||`).
- Proper indent handling of closing brackets.
- Logging and benchmarking of parse performance as part of the CI pipeline.
- Parsing of object references with defaults like `my_db..my_table`.
- Support for the `INTERVAL '4 days'` style interval expression.
- Configurable trailing or leading comma linting.
- Configurable indentation for `JOIN` clauses.
- Rules now have their own logging interface to improve debugging ability.
- Snowflake and Postgres dialects.
- Support for a `.sqlfluffignore` file to ignore certain paths.
- More generic interfaces for managing keywords in dialects, including `set`
  interfaces for managing and creating keywords and the `Ref.keyword()` method
  to refer to them, and the ability to refer directly to keyword names in
  most grammars using strings directly. Includes `SegmentGenerator` objects
  to bind dialect objects at runtime from sets. Thanks [@Katzmann1983](https://github.com/Katzmann1983)!
- Rule `L029` for using unreserved keywords as variable names.
- The jinja templater now allows macros loaded from files, and the
  hydration of variables ending in `_path` in the config files.
- JSON operators and the `DISTINCT ON ()` syntax for the postgres dialect.

### Changed

- Refactor of whitespace and non-code handling so that segments are
  less greedy and default to not holding whitespace on ends. This allows
  more consistent linting rule application.
- Change config file reading to _case-sensitive_ to support case
  sensitivity in jinja templating.
- Non-string values (including lists) now function in the python
  and jinja templating libraries.
- Validation of the match results of grammars has been reduced. In
  production cases the validation will still be done, but only on
  _parse_ and not on _match_.
- At low verbosities, python level logging is also reduced.
- Some matcher rules in the parser can now be classified as _simple_
  which allows them to shortcut some of the matching routines.
- Yaml output now double quotes values with newlines or tab characters.
- Better handling on hanging and closing indents when linting rule L003.
- More capable handline of multi-line comments so that indentation
  and line length parsing works. This involves some deep changes to the
  lexer.
- Getting violations from the linter now automatically takes into account
  of ignore rules and filters.
- Several bugfixes, including catching potential infinite regress during
  fixing of files, if one fix would re-introduce a problem with another.
- Behaviour of the `Bracketed` grammar has been changed to treat its
  content as a `Sequence` rather than a `OneOf`.
- Move to `SandboxedEnvironment` rather than `Environment` for jinja
  templating for security.
- Improve reporting of templating issues, especially for the jinja templater
  so that missing variables are rendered as blanks, but still reported as
  templating violations.

## [0.3.1] - 2020-02-17

### Added

- Support for `a.b.*` on top of `a.*` in select target expressions.

## [0.3.0] - 2020-02-15

### Changed

- Deprecated python 2.7 and python 3.4 which are now both past
  their maintenance horizon. The 0.2.x branch will remain available
  for continued development for these versions.
- Rule L003 is now significantly smarter in linting indentation
  with support for hanging indents and comparison to the most
  recent line which doesn't have an error. The old (more simple)
  functionality of directly checking whether an indent was a
  multiple of a preset value has been removed.
- Fixed the "inconsistent" bug in L010. Thanks [@nolanbconaway](https://github.com/nolanbconaway).
- Updated logging of parsing and lexing errors to have more useful
  error codes.
- Changed parsing of expressions to favour functions over identifiers
  to [fix the expression bug](https://github.com/sqlfluff/sqlfluff/issues/96).
- Fixed the "inconsistent" bug in L010. Thanks [@nolanbconaway](https://github.com/nolanbconaway).
- Moved where the `SELECT` keyword is parsed within a select statement,
  so that it belongs as part of the newly renamed `select_clause` (renamed
  from previously `select_target_group`).
- Clarified handling of the `type` and `name` properties of the BaseSegment
  class and its children. `name` should be specific to a particular kind
  of segment, and `type` should express a wider group. Handling of the
  `newline`, `whitespace` and `comma` segments has been updated so that
  we use the `type` property for most use cases rather than `name`.

### Added

- _Meta segments_ for indicating where things can be present in the parsed
  tree. This is mostly illustrated using the `Indent` and `Dedent` segments
  used for indicating the position of theoretical indents in the structure.
  Several helper functions have been added across the codebase to handle
  this increase in the kinds of segments which might be encountered by
  various grammars.
- Rule L016 has been added to lint long lines. In the `fix` phase of this
  rule, there is enough logic to try and reconstruct a sensible place for
  line breaks as re-flow the query. This will likely need further work
  and may still encounter places where it doesn't fix all errors but should
  be able to deal with the majority of simple cases.
- BigQuery dialect, initially just for appropriate quoting.
- Added parsing of DDL statements such as `COMMIT`, `DROP`, `GRANT`, `REVOKE`
  and `ROLLBACK`. Thanks [@barrywhart](https://github.com/barrywhart).
- `--format` option to the `parse` command that allows a yaml output. This
  is mostly to make test writing easier in the development process but
  might also be useful for other things.
- Parsing of set operations like `UNION`.
- Support for the `diff-cover` tool. Thanks [@barrywhart](https://github.com/barrywhart).
- Enabled the `fix` command while using `stdin`. Thanks [@nolanbconaway](https://github.com/nolanbconaway).
- Rule to detect incorrect use of `DISTINCT`. Thanks [@barrywhart](https://github.com/barrywhart).
- Security fixes from DeepCover. Thanks [@sanketsaurav](https://github.com/sanketsaurav).
- Automatic fix testing, to help support the newer more complicated rules.
- Interval literals
- Support for the `source` macro from dbt. Thanks [@Dandandan](https://github.com/Dandandan)
- Support for functions with spaces between the function name and the brackets
  and a linting rule `L017` to catch this.
- Efficiency cache for faster pruning of the parse tree.
- Parsing of array notation as using in BigQuery and Postgres.
- Enable the `ignore` parameter on linting and fixing commands to ignore
  particular kinds of violations.

## [0.2.4] - 2019-12-06

### Added

- A `--code-only` option to the `parse` command to spit out a more
  simplified output with only the code elements.
- Rules can now optionally override the description of the violation
  and pass that back via the `LintingResult`.

### Changed

- Bugfix, correct missing files in `setup.py` `install_requires` section.
- Better parsing of the _not equal_ operator.
- Added more exclusions to identifier reserved words to fix cross joins.
- At verbosity levels 2 or above, the root config is printed and then any
  diffs to that for specific files are also printed.
- Linting and parsing of directories now reports files in alphabetical
  order. Thanks [@barrywhart](https://github.com/barrywhart).
- Better python 2.7 stability. Thanks [@barrywhart](https://github.com/barrywhart).
- Fixing parsing of `IN`/`NOT IN` and `IS`/`IS NOT`.

## [0.2.3] - 2019-12-02

### Changed

- Bugfix, default config not included.

## [0.2.2] - 2019-12-02

### Changed

- Tweak rule L005 to report more sensibly with newlines.
- Rework testing of rules to be more modular.
- Fix a config file bug if no root config file was present for some
  values. Thanks [@barrywhart](https://github.com/barrywhart).
- Lexing rules are now part of the dialect rather than a
  global so that they can be overridden by other dialects
  when we get to that stage.

## [0.2.0] - 2019-12-01

### Added

- Templating support (jinja2, python or raw).
  - Variables + Macros.
  - The `fix` command is also sensitive to fixing over templates
    and will skip certain fixes if it feels that it's conflicted.
- Config file support, including specifying context for the templater.
- Documentation via Sphinx and readthedocs.
  - Including a guide on the role of SQL in the real world.
    Assisted by [@barrywhart](https://github.com/barrywhart).
- Documentation LINTING (given we're a linting project) introduced in CI.
- Reimplemented L006 & L007 which lint whitespace around operators.
- Ability to configure rule behaviour directly from the config file.
- Implemented L010 to lint capitalisation of keywords.
- Allow casting in the parser using the `::` operator.
- Implemented `GROUP BY`and `LIMIT`.
- Added `ORDER BY` using indexes and expressions.
- Added parsing of `CASE` statements.
- Support for window/aggregate functions.
- Added linting and parsing of alias expressions.

### Changed

- Fixed a bug which could cause potential infinite recursion in configuration
- Changed how negative literals are handled, so that they're now a compound segment
  rather than being identified at the lexing stage. This is to allow the parser
  to resolve the potential ambiguity.
- Restructure of rule definitions to be more streamlined and also enable
  autodocumentation. This includes a more complete `RuleSet` class which now
  holds the filtering code.
- Corrected logging in fix mode not to duplicate the reporting of errors.
- Now allows insert statements with a nested `with` clause.
- Fixed verbose logging during parsing.
- Allow the `Bracketed` grammar to optionally match empty brackets using
  the optional keyword.

## [0.1.5] - 2019-11-11

### Added

- Python 3.8 Support!

### Changed

- Moved some of the responsibility for formatted logging into the linter to mean that we can
  log progressively in large directories.
- Fixed a bug in the grammar where one of the return values was messed up.

## [0.1.4] - 2019-11-10

### Added

- Added a `--exclude-rules` argument to most of the commands to allow rule users
  to exclude specific subset of rules, by [@sumitkumar1209](https://github.com/sumitkumar1209)
- Added lexing for `!=`, `~` and `::`.
- Added a new common segment: `LambdaSegment` which allows matching based on arbitrary
  functions which can be applied to segments.
- Recursive Expressions for both arithmetic and functions, based heavily off the grammar
  provided by the guys at [CockroachDB](https://www.cockroachlabs.com/docs/stable/sql-grammar.html#select_stmt).
- An `Anything` grammar, useful in matching rather than in parsing to match anything.

### Changed

- Complete rewrite of the bracket counting functions, using some centralised class methods
  on the `BaseGrammar` class to support common matching features across multiple grammars.
  In particular this affects the `Delimited` grammar which is now _much simpler_ but does
  also require _slightly_ more liberal use of terminators to match effectively.
- Rather than passing around multiple variables during parsing and matching, there is now
  a `ParseContext` object which contains things like the dialect and various depths. This
  simplifies the parsing and matching code significantly.
- Bracket referencing is now done from the dialect directly, rather than in individual
  Grammars (except the `Bracketed` grammar, which still implements it directly). This
  takes out some originally duplicated code.
- Corrected the parsing of ordering keywords in and `ORDER BY` clause.

### Removed

- Removed the `bracket_sensitive_forward_match` method from the `BaseGrammar`. It was ugly
  and not flexible enough. It's been replaced by a suite of methods as described above.

## [0.1.3] - 2019-10-30

### Changed

- Tweak to the L001 rule so that it doesn't crash the whole thing.

## [0.1.2] - 2019-10-30

### Changed

- Fixed the errors raised by the lexer.

## [0.1.1] - 2019-10-30

### Changed

- Fixed which modules from sqlfluff are installed in the setup.py. This affects
  the `version` command.

## [0.1.0] - 2019-10-29

### Changed

- _Big Rewrite - some loss in functionality might be apparent compared
  to pre-0.1.0. Please submit any major problems as issues on github_
- Changed unicode handling for better escape codes in python 2.
  Thanks [@mrshu](https://github.com/mrshu)
- BIG rewrite of the parser, completely new architecture. This introduces
  breaking changes and some loss of functionality while we catch up.
  - In particular, matches now return partial matches to speed up parsing.
  - The `Delimited` matcher has had a significant re-write with a major
    speedup and broken the dependency on `Sequence`.
  - Rewrite of `StartsWith` and `Sequence` to use partial matches properly.
  - Different treatment of numeric literals.
  - Both `Bracketed` and `Delimited` respect bracket counting.
  - MASSIVE rewrite of `Bracketed`.
- Grammars now have timers.
- Joins properly parsing,
- Rewrite of logging to selectively output commands at different levels
  of verbosity. This uses the `verbosity_logger` method.
- Added a command line `sqlfluff parse` option which runs just the parsing step
  of the process to better understand how a file is being parsed. This also
  has options to configure how deep we recurse.
- Complete Re-write of the rules section, implementing new `crawlers` which
  implement the linting rules. Now with inbuilt fixers in them.
- Old rules removed and re implemented so we now have parity with the old rule sets.
- Moved to using Ref mostly within the core grammar so that we can have recursion.
- Used recursion to do a first implementation of arithmetic parsing. Including a test for it.
- Moved the main grammar into a separate dialect and renamed source and test files accordingly.
- Moved to file-based tests for the ansi dialect to make it easier to test using the tool directly.
- As part of file tests - expected outcomes are now encoded in yaml to make it easier to write new tests.
- Vastly improved readability and debugging potential of the \_match logging.
- Added support for windows line endings in the lexer.

## [0.0.7] - 2018-11-19

### Added

- Added a `sqlfluff fix` as a command to implement auto-fixing of linting
  errors. For now only `L001` is implemented as a rule that can fix things.
- Added a `rules` command to introspect the available rules.
- Updated the cli table function to use the `testwrap` library and also
  deal a lot better with longer values.
- Added a `--rules` argument to most of the commands to allow rule users
  to focus their search on a specific subset of rules.

### Changed

- Refactor the cli tests to use the click CliRunner. Much faster

## [0.0.6] - 2018-11-15

### Added

- Number matching

### Changed

- Fixed operator parsing and linting (including allowing the exception of `(*)`)

## [0.0.5] - 2018-11-15

### Added

- Much better documentation including the DOCS.md

### Changed

- Fixed comma parsing and linting

## [0.0.4] - 2018-11-14

### Added

- Added operator regexes
- Added a priority for matchers to resolve some ambiguity
- Added tests for operator regexes
- Added ability to initialise the memory in rules

## [0.0.3] - 2018-11-14

### Added

- Refactor of rules to allow rules with memory
- Adding comma linting rules (correcting the single character matchers)
- Adding mixed indentation linting rules
- Integration with CircleCI, CodeCov and lots of badges

### Changed

- Changed import of version information to fix bug with importing config.ini
- Added basic violations/file reporting for some verbosities
- Refactor of rules to simplify definition
- Refactor of color cli output to make it more reusable

## [0.0.2] - 2018-11-09

### Added

- Longer project description
- Proper exit codes
- colorama for colored output

### Changed

- Significant CLI changes
- Much improved output from CLI

## [0.0.1] - 2018-11-07

### Added

- Initial Commit! - VERY ALPHA
- Restructure into [package layout](https://blog.ionelmc.ro/2014/05/25/python-packaging/#the-structure)
- Adding Tox and Pytest so that they work
