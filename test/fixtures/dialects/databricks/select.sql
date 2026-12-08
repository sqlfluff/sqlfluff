select *
from shopify_cz.order
;

SELECT *
FROM IDENTIFIER('table_name')
;

SELECT *
FROM IDENTIFIER('schema_name' || '.table_name')
;

SELECT IDENTIFIER('col_name'), identifier_suffix(col_name)
FROM my_table
;

CREATE OR REFRESH MATERIALIZED VIEW my_view AS
SELECT
    id COLLATE UTF8_LCASE
FROM my_source;

-- Dynamic function names using the IDENTIFIER clause
SELECT IDENTIFIER('my_catalog.shared.my_function')(column_name)
FROM my_table;

SELECT IDENTIFIER('my_catalog.shared.my_function')(column_name) AS alias_name
FROM my_table;

SELECT IDENTIFIER('my_catalog.shared.my_function')(column_name) alias_name
FROM my_table;

SELECT IDENTIFIER(:catalog || '.shared.my_function')(column_name) AS alias_name
FROM my_table;

SELECT IDENTIFIER(:agg)(c1) OVER (PARTITION BY c2) AS alias_name
FROM my_table;
