-- https://duckdb.org/2025/02/25/prefix-aliases-in-sql
SELECT a: 42;

SELECT "forty two": 42;

SELECT
    e: 1 + 2,
    f: len('asdf'),
    s: (SELECT 42);

SELECT DISTINCT x: tbl.a FROM tbl;

FROM x: tbl
SELECT x.a;

SELECT * FROM r: range(10);

SELECT * FROM s: (SELECT 42);

SELECT p.a, q.c
FROM p: tbl
INNER JOIN q: other_tbl ON p.a = q.a;

SELECT * FROM (x: tbl INNER JOIN y: other_tbl ON x.a = y.a);

SELECT * FROM tbl, s: LATERAL (SELECT tbl.a);
