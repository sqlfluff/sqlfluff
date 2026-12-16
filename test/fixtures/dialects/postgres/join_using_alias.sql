-- https://www.postgresql.org/docs/current/sql-select.html#SQL-FROM
SELECT
    j.id,
    t1.a,
    t2.b
FROM t1
INNER JOIN t2 USING (id) AS j;

SELECT j.id
FROM t1
LEFT JOIN t2 USING (id, name) AS j
WHERE j.name IS NOT NULL;

SELECT
    j.id,
    k.id
FROM t1
INNER JOIN t2 USING (id) AS j
FULL OUTER JOIN t3 USING (id) AS k;
