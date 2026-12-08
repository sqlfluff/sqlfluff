-- Dynamic function invocation through the IDENTIFIER clause
-- https://docs.databricks.com/en/sql/language-manual/sql-ref-names-identifier-clause.html

-- The resolved name may carry a column alias.
SELECT
    IDENTIFIER('my_catalog.shared.my_function')(column_name) AS alias_name
FROM my_table;

-- The resolved name may carry an implicit alias.
SELECT
    IDENTIFIER('my_catalog.shared.my_function')(column_name)
    alias_name
FROM my_table;

-- No alias is also valid.
SELECT
    IDENTIFIER('my_catalog.shared.my_function')(column_name)
FROM my_table;

-- The resolved name may use a parameter marker and string concatenation.
SELECT
    IDENTIFIER(:catalog || '.shared.my_function')(column_name) AS alias_name
FROM my_table;

-- Wrapping the call in brackets is also valid.
SELECT
    (IDENTIFIER('my_catalog.shared.my_function')(column_name)) AS alias_name
FROM my_table;
