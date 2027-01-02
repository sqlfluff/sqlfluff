-- https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-qry-select-offset
SELECT
    name,
    age
FROM person ORDER BY name LIMIT 2 OFFSET 3;

SELECT
    name,
    age
FROM person ORDER BY name OFFSET length('SPARK');

SELECT
    name,
    age
FROM person ORDER BY name LIMIT :page_size OFFSET :first_row;
