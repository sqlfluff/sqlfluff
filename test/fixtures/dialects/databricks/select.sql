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

SELECT
    IDENTIFIER('my_catalog.shared.my_function')(column_name) AS alias_name,
    IDENTIFIER('my_catalog.shared.my_function')(column_name) implicit_alias,
    IDENTIFIER(:catalog || '.shared.my_function')(column_name) AS param_alias,
    my_catalog.shared.IDENTIFIER('my_function')(column_name) AS qualified_base_alias,
    IDENTIFIER('my_catalog').shared.my_function(column_name) AS qualified_prefix_alias
FROM my_table;
