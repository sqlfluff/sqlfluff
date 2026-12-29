SELECT 1 FROM DUMMY;

SELECT CURRENT_DATE, CURRENT_UTCTIMESTAMP, CURRENT_USER, CURRENT_SCHEMA, SYSUUID
FROM DUMMY;

-- TOP and LIMIT
SELECT TOP 10 a FROM t;

SELECT TOP 10 DISTINCT a, b FROM t;

SELECT TOP ? a FROM t;

SELECT DISTINCT a FROM t;

SELECT a FROM t ORDER BY a LIMIT 10;

SELECT a FROM t LIMIT 10 OFFSET 5;

SELECT a FROM t ORDER BY a DESC NULLS LAST LIMIT 10 OFFSET 5 TOTAL ROWCOUNT;

SELECT a FROM t LIMIT :n OFFSET :m;

SELECT a FROM t ORDER BY a COLLATE GERMAN ASC, b;

-- Local temporary tables start with a #, which isn't a comment.
SELECT a, #tmp.b FROM #tmp WHERE #tmp.b > 1;

SELECT a -- A comment
FROM my_schema.#tmp AS x;

-- Identifiers can contain # and $
SELECT col#1, col$2, _col3, "$rowid$", "a""b" FROM "_SYS_BIC"."my.package/MY_VIEW";

-- Words which other dialects reserve
SELECT partition, interval, rows, ignore, respect, offset, class, value, hint, key FROM t;

SELECT rows, range, groups FROM t ORDER BY rows, range DESC, groups;

SELECT a AS partition, many.b FROM t many INNER JOIN u one ON many.a = one.a;

-- A backslash doesn't escape a quote
SELECT '\', 'it''s', '' FROM t WHERE path LIKE '%\' OR path = 'C:\';

-- Set operators
SELECT a FROM t UNION SELECT a FROM u;

SELECT a FROM t UNION ALL SELECT a FROM u ORDER BY a LIMIT 5;

SELECT a FROM t UNION DISTINCT SELECT a FROM u;

SELECT a FROM t EXCEPT SELECT a FROM u;

SELECT a FROM t MINUS SELECT a FROM u;

SELECT a FROM t INTERSECT SELECT a FROM u;

-- WITH
WITH q1 (c1, c2) AS (SELECT a, b FROM t),
q2 AS (SELECT MAX(c1) AS m FROM q1)
SELECT q1.c1, q2.m FROM q1 CROSS JOIN q2;

-- Subqueries don't need an alias
SELECT a FROM (SELECT a FROM t);

SELECT a, (SELECT MAX(b) FROM u) AS m FROM t WHERE (a, b) IN (SELECT c, d FROM v);
