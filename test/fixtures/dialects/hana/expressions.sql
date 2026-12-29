-- Comparisons with a list of values, or with a query
SELECT a FROM t WHERE a = ANY (1, 2);

SELECT a FROM t WHERE a <> ALL ('x', 'y') AND b = SOME (1, 2);

SELECT a FROM t WHERE a >= ALL (SELECT b FROM u);

SELECT a FROM t WHERE a = ANY (SELECT b FROM u UNION SELECT c FROM v);

-- LIKE_REGEXPR and MEMBER OF
SELECT a FROM t WHERE a LIKE_REGEXPR '^[0-9]+\.\d$';

SELECT a FROM t WHERE a NOT LIKE_REGEXPR 'abc' FLAG 'i' AND b = 1;

SELECT a FROM t WHERE a LIKE 'x%' ESCAPE '\' OR a NOT LIKE '%y';

SELECT a FROM t WHERE 1 MEMBER OF arr OR 2 NOT MEMBER OF arr;

SELECT a FROM t WHERE a BETWEEN 1 AND 2 AND b IS NOT NULL AND EXISTS (SELECT c FROM u);

-- Sequences
SELECT my_seq.NEXTVAL FROM DUMMY;

SELECT my_schema.my_seq.CURRVAL AS val, a FROM t;

SELECT "MySchema"."MySeq".NEXTVAL + 1 FROM DUMMY;

-- Parameters
SELECT a FROM t WHERE a = ? AND b = :p1 AND c IN (:p2, :limit);

SELECT :p1 || '_x' AS a, ABS(:p2), -:p3 FROM DUMMY;

SELECT CASE WHEN a = 1 THEN :p1 ELSE NULL END AS b, CASE a WHEN 1 THEN 'x' END AS c FROM t;

SELECT 'a' || b || 'c' FROM t WHERE a != 1 AND c = date'2024-01-01';

SELECT TRUE, FALSE, UNKNOWN, NULL FROM t WHERE a = UNKNOWN;

-- Constants
SELECT 1, 1.5, .5, 1e10, 1.234e2, 0x0abc, N'abc', X'00abcd', x'dcba00' FROM DUMMY;

SELECT date'2024-01-01', TIME '01:02:03', TIMESTAMP '2024-01-01 01:02:03' FROM DUMMY;
