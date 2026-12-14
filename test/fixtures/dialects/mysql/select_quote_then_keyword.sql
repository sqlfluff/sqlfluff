-- A closing backtick is a code boundary: a following keyword starts the next
-- clause even without whitespace.
SELECT `a`FROM t;

SELECT a FROM `t`WHERE a > 1;
