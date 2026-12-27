-- Spark SQL variable substitution
-- https://spark.apache.org/docs/latest/configuration.html#runtime-sql-configuration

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
WHERE path = ${env:ProgramFiles(x86)}
    AND other = ${system:foo/bar};

SELECT *
FROM t
WHERE k = ${spark.sql.shuffle.partitions};

SELECT *
FROM t
LIMIT ${n};

-- Inside a quoted string, `${...}` is lexed as a quoted literal, not a variable.
SELECT *
FROM t
WHERE s = '${not_a_variable}';

SELECT a FROM t_${sfx};

SELECT col_${n};

SELECT ${prefix}_col FROM t_${year}_${month};

SELECT ${prefix}${col} FROM t;
