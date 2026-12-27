SELECT t.n
FROM (SELECT 1 AS x) AS s
CROSS JOIN LATERAL EXPLODE(ARRAY(s.x)) AS t(n);

SELECT
    s.id,
    t.n
FROM source_table AS s
LEFT JOIN LATERAL EXPLODE(s.items) AS t(n) ON t.n > 1;

SELECT
    t1.c1,
    l.c2
FROM t1
INNER JOIN LATERAL (
    SELECT t2.c2
    FROM t2
    WHERE t1.c1 = t2.c1
) AS l ON l.c2 = t1.c2;

SELECT t.n
FROM LATERAL EXPLODE(ARRAY(1, 2)) AS t(n);
