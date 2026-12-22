-- Spark allows whitespace and newlines around the dots of a qualified name.
SELECT t . a, t
    .b
FROM cat . sch . tbl AS t;

SELECT a
FROM cat.sch
    .tbl;

SELECT a
FROM cat.
    sch.tbl;
