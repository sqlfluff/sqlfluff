-- A closing quote is a code boundary too: after a quoted name or a string, a
-- following keyword starts the next clause even without whitespace.
SELECT "a"FROM t;

SELECT 'x'FROM t;

SELECT a FROM "t"WHERE a > 1;

SELECT a FROM t WHERE b = 'x'ORDER BY a;

SELECT a FROM t GROUP BY "a"HAVING count(*) > 1;

SELECT a FROM t ORDER BY "a"LIMIT 1;

SELECT 'x'UNION SELECT 'y';
