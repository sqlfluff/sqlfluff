-- PostgreSQL 14+: a table alias for the join columns of USING
SELECT j.id, a.x, b.y
FROM a
INNER JOIN b USING (id) AS j;

SELECT j.id, j.x
FROM a
LEFT JOIN b USING (id, x) AS j
WHERE j.x > 1;

SELECT j.id
FROM a
FULL OUTER JOIN b USING (id) AS j
ORDER BY j.id;

SELECT j1.id
FROM a
JOIN b USING (id) AS j1
JOIN c USING (id) AS j2;

SELECT "J".id
FROM (a JOIN b USING (id) AS "J");

SELECT *
FROM a
JOIN b USING (id) AS j
JOIN c ON j.id = c.id;
