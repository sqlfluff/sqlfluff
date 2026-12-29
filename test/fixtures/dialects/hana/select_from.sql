-- Join cardinality
SELECT t.a, u.b FROM t LEFT OUTER MANY TO ONE JOIN u ON t.a = u.a;

SELECT t.a, u.b FROM t INNER MANY TO EXACT ONE JOIN u ON t.a = u.a;

SELECT t.a, u.b FROM t MANY TO MANY JOIN u ON t.a = u.a;

SELECT x.a, y.b FROM t AS x EXACT ONE TO MANY JOIN u AS y ON x.a = y.a;

SELECT x.a, y.b FROM t x LEFT ONE TO ONE JOIN u y ON x.a = y.a;

SELECT t.a, u.b FROM t EXACT ONE TO EXACT ONE JOIN u ON t.a = u.a;

SELECT t.a, u.b FROM t FULL OUTER JOIN u ON t.a = u.a CROSS JOIN v;

-- LATERAL
SELECT t.a, x.b FROM t, LATERAL (SELECT u.b FROM u WHERE u.a = t.a) AS x;

SELECT t.a, x.b FROM t CROSS JOIN LATERAL my_function(t.a) AS x;

-- Partitions
SELECT a FROM t PARTITION (1, 2);

SELECT x.a FROM my_schema.t PARTITION (1) AS x WHERE x.a > 1;

SELECT x.a FROM t PARTITION (1) x;

-- TABLESAMPLE
SELECT a FROM t TABLESAMPLE (10);

SELECT a FROM t TABLESAMPLE SYSTEM (0.5);

SELECT x.a FROM t AS x TABLESAMPLE BERNOULLI (10);

-- Table variables and functions
SELECT a FROM :lt_items;

SELECT x.a FROM :lt_items AS x INNER JOIN :lt_other AS y ON x.a = y.a;

SELECT * FROM SERIES_GENERATE_INTEGER(1, 0, 10);

SELECT a FROM my_schema.my_function(1, :p2) AS f;

SELECT x.a, x.o FROM UNNEST(ARRAY(1, 2, 3)) WITH ORDINALITY AS x (a, o);

-- The parameters of a calculation view
SELECT a FROM "_SYS_BIC"."my.package/MY_VIEW" ('PLACEHOLDER' = ('$$P_YEAR$$', '2024'));

SELECT a FROM "_SYS_BIC"."my.package/MY_VIEW" (
    PLACEHOLDER."$$P_YEAR$$" => '2024',
    PLACEHOLDER."$$P_MONTH$$" => :p_month
);

-- System-versioned and application-time tables
SELECT a FROM t FOR SYSTEM_TIME AS OF '2024-01-01';

SELECT x.a FROM t FOR SYSTEM_TIME FROM '2024-01-01' TO '2024-02-01' AS x;

SELECT a FROM t FOR SYSTEM_TIME BETWEEN '2024-01-01' AND '2024-02-01' WHERE a > 1;

SELECT a FROM t FOR APPLICATION_TIME AS OF '2024-01-01' ORDER BY a;

-- Time travel
SELECT a FROM t AS OF COMMIT ID 30;

SELECT a FROM t AS OF UTCTIMESTAMP '2024-01-02 02:00:00';

SELECT a FROM t WHERE a > 1 AS OF COMMIT ID 30;

SELECT x.a FROM t AS x AS OF UTCTIMESTAMP '2024-01-02 02:00:00';
