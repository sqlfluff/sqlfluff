explain (
    analyze true,
    analyse true,
    verbose true,
    costs true,
    settings true,
    buffers true,
    wal true,
    timing true,
    summary true,
    format xml
) select 1;

explain (
    analyze false,
    analyse false,
    verbose false,
    costs false,
    settings false,
    buffers false,
    wal false,
    timing false,
    summary false,
    format xml
) select 1;

explain (
    analyze,
    analyse,
    verbose,
    costs,
    settings,
    buffers,
    wal,
    timing,
    summary,
    format xml
) select 1;

explain analyze verbose select 1;

explain analyse verbose select 1;

explain analyze select 1;

explain analyse select 1;

explain (format text) select 1;

explain (format json) select 1;

explain (format yaml) select 1;

explain (
    analyze on,
    verbose off,
    costs 1,
    buffers 0,
    generic_plan,
    memory true,
    serialize
) select 1;

explain (serialize none, generic_plan off) select 1;

explain (analyze, serialize text) select 1;

explain (analyze, serialize binary, memory) select 1;

select memory, serialize, generic_plan from explain_tbl;

explain execute query(100, 200);

explain analyze verbose execute query;

explain (analyze, buffers) execute query('a');

explain declare c cursor for select 1;

explain (costs off) declare c scroll cursor with hold for select a from foo;

explain create table bar as select a from foo;

explain analyze create temp table if not exists bar (a) on commit drop as select 1 with no data;

explain create materialized view baz as select a from foo;

explain (analyze) create materialized view if not exists baz as select a from foo with no data;
