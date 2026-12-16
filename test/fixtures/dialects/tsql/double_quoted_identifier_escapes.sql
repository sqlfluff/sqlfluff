-- A double-quoted identifier can hold any character. A double quote in it
-- is written twice, and that's its only escape: a backslash is an ordinary
-- character.
-- https://learn.microsoft.com/en-us/sql/relational-databases/databases/database-identifiers#double-quote-delimited-identifiers

-- "a""b" names a"b
SELECT "a""b" FROM dbo.t;

SELECT 1 AS "a\";

SELECT "col" AS """quoted""" FROM "dbo"."t""1";
