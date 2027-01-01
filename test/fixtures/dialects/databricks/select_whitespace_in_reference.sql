-- Databricks allows whitespace and newlines around the dots of a qualified name.
SELECT t . a, t
    .b
FROM main . sch . tbl AS t;

SELECT a
FROM main.sch
    .tbl;

SELECT a
FROM IDENTIFIER('main') . sch . tbl;
