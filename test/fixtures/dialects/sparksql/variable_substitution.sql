-- Spark SQL variable substitution
-- https://spark.apache.org/docs/latest/sql-ref-syntax-aux-conf-mgmt-set.html

SET foo = (1, 3);

SELECT *
FROM t
WHERE bar IN ${foo};

SELECT *
FROM t
WHERE bar NOT IN ${foo};

SELECT *
FROM t
WHERE bar = ${val};

SELECT ${col}
FROM ${db}.${tbl}
WHERE dt = ${system:run_date}
    AND region = ${env:DEFAULT_REGION};

SELECT *
FROM t
WHERE k = ${spark.sql.shuffle.partitions};

SELECT *
FROM t
WHERE s = '${not_a_variable}';
