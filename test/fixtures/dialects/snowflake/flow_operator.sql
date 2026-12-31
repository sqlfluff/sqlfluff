SHOW WAREHOUSES ->> SELECT "name", "state", "type", "size" FROM $1;

SHOW WAREHOUSES
->> SELECT "name", "size"
FROM $1
WHERE "size" IN ('Small', 'Medium')
ORDER BY "name";

SELECT * FROM table_1
->> SELECT * FROM table_2
->> SELECT a.id, b.id FROM $1 AS a INNER JOIN $2 AS b ON a.id = b.id;

CREATE OR REPLACE TABLE test_sql_pipe_dml (a INT)
->> INSERT INTO test_sql_pipe_dml VALUES (1), (2), (3)
->> DELETE FROM test_sql_pipe_dml WHERE a = 1
->> SELECT
    (SELECT "number of rows inserted" FROM $2) AS rows_inserted,
    (SELECT "number of rows deleted" FROM $1) AS rows_deleted;

BEGIN TRANSACTION
->> UPDATE test_sql_pipe_dml SET a = 2 WHERE a = 3
->> COMMIT
->> DROP TABLE test_sql_pipe_dml;

-- Lambda functions still use the single arrow
SELECT FILTER(vals, x -> x > 1) AS kept FROM table_1
->> SELECT kept FROM $1;

BEGIN
    SHOW TABLES ->> SELECT "name" FROM $1;
    RETURN 1;
END;
