-- Db2 data change table references. The result of a data change statement can
-- be used as a table in a FROM clause.
-- https://www.ibm.com/docs/en/db2/11.5?topic=statements-select

SELECT * FROM FINAL TABLE (INSERT INTO t (a) VALUES (1));

SELECT * FROM FINAL TABLE (INSERT INTO t (a) VALUES (1)) AS inserted;

SELECT * FROM OLD TABLE (DELETE FROM t WHERE a = 1);

SELECT * FROM NEW TABLE (UPDATE t SET a = 1 WHERE b = 2);

SELECT * FROM FINAL TABLE (
    MERGE INTO t USING u ON t.a = u.a
    WHEN MATCHED THEN UPDATE SET b = u.b
    WHEN NOT MATCHED THEN INSERT (a, b) VALUES (u.a, u.b)
);

SELECT f.a
FROM FINAL TABLE (INSERT INTO t (a) VALUES (1)) AS f
WHERE f.a > 0;

INSERT INTO audit (a, b)
SELECT a, b FROM FINAL TABLE (UPDATE t SET b = 2);
