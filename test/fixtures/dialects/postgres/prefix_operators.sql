-- Prefix operators
-- https://www.postgresql.org/docs/current/functions-textsearch.html
-- https://www.postgresql.org/docs/current/functions-math.html
SELECT !! to_tsquery('cat');

SELECT !! 'cat & rat';

SELECT !! query FROM searches;

SELECT !! CAST('cat' AS tsquery);

SELECT to_tsvector(body) @@ !! to_tsquery('rat') FROM docs;

SELECT @ -5.0, |/ 25.0, ||/ 64.0;

SELECT @ (a - b), |/ abs(c), ||/ d FROM t;

SELECT @x, |/x, ||/x FROM t WHERE @ x > 1;

SELECT a || /* comment */ b FROM t;

SELECT x BETWEEN @ a AND 10, x NOT BETWEEN ||/ a AND !! b FROM t;
