-- A star is a code boundary too: a following keyword starts the next clause
-- even without whitespace.
SELECT *FROM t;

SELECT t.*FROM t;

SELECT a, *FROM t;

SELECT *FROM t WHERE a > 1;
