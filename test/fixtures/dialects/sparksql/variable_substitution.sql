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

-- Function names
SELECT f_${n}(a);

SELECT
    ${f}(a),
    ${db}.${f}(a, b),
    db.${prefix}_f() + 1 AS x
FROM t;

SELECT * FROM f_${n}(a);

CREATE FUNCTION f_${n} AS 'com.example.F';

DROP FUNCTION IF EXISTS f_${n};

-- Interval values
SELECT INTERVAL ${n} DAYS;

SELECT INTERVAL ${n} DAYS -${m} HOURS AS i;

SELECT a
FROM t
WHERE dt > current_date() - INTERVAL ${n} DAYS
    AND b = 1;

-- Aliases
SELECT a AS ${b}
FROM ${tbl} x
INNER JOIN u AS ${y} ON x.id = ${y}.id;
