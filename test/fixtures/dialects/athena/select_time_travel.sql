SELECT * FROM iceberg_table FOR TIMESTAMP AS OF TIMESTAMP '2020-01-01 10:00:00 UTC';

SELECT * FROM iceberg_table FOR TIMESTAMP AS OF (current_timestamp - interval '1' day);

SELECT * FROM my_db.iceberg_table FOR VERSION AS OF 949530903748831860;

SELECT
    table1.*,
    table2.*
FROM my_db.iceberg_table FOR TIMESTAMP AS OF (current_timestamp - interval '1' day) AS table1
FULL JOIN my_db.iceberg_table FOR VERSION AS OF 5487432386996890161 AS table2
    ON table1.ts = table2.ts
WHERE (table1.id IS NULL OR table2.id IS NULL);
