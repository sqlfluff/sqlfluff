-- LATERAL before a table-valued function
SELECT t.n
FROM (SELECT 1 AS x) AS s
CROSS JOIN LATERAL EXPLODE(ARRAY(s.x)) AS t(n);

SELECT t.n
FROM src AS s
JOIN LATERAL EXPLODE(s.arr) t(n) ON s.id = t.n;

SELECT t.n
FROM src AS s
LEFT OUTER JOIN LATERAL EXPLODE(s.arr) AS t(n) ON t.n > 1;

SELECT
    a.n,
    b.m
FROM src AS s
JOIN LATERAL EXPLODE(s.arr) AS a(n)
JOIN LATERAL EXPLODE(s.other_arr) AS b(m);

SELECT t.n
FROM LATERAL EXPLODE(ARRAY(1, 2)) AS t(n);

-- LATERAL before a subquery
SELECT q.y
FROM src AS s
CROSS JOIN LATERAL (SELECT s.x + 1 AS y) AS q;

SELECT q.y
FROM src AS s, LATERAL (SELECT s.x + 1 AS y) AS q;

-- LATERAL in a shared source for INSERT
FROM src AS s
CROSS JOIN LATERAL EXPLODE(s.arr) AS t(n)
INSERT INTO target
SELECT t.n;

-- LATERAL isn't reserved, so it can still name a table
SELECT lateral.a
FROM lateral;

SELECT s.a
FROM src AS s
JOIN lateral ON s.a = lateral.a;
