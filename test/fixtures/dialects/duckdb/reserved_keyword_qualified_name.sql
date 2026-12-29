-- Reserved keywords are allowed after the first part of a qualified name.
SELECT * FROM my_catalog.default.my_table;

FROM my_catalog.default.my_table;

SELECT a.id
FROM my_catalog.default.my_table AS a
INNER JOIN my_catalog.sales.order AS b ON a.id = b.id;

SELECT * FROM my_schema.'my_table';

CREATE TABLE my_catalog.default.my_table (id INTEGER);

INSERT INTO my_catalog.default.my_table VALUES (1);

DROP TABLE my_catalog.default.my_table;

CREATE SCHEMA my_catalog.default;

DROP SCHEMA my_catalog.default;

SHOW TABLES FROM my_catalog.default;

USE my_catalog.default;
