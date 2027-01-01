EXPLAIN SELECT 1;

EXPLAIN AST SELECT 1;

EXPLAIN AST ALTER TABLE t1 DELETE WHERE date = today();

EXPLAIN SYNTAX SELECT * FROM system.numbers AS a WHERE a.number = 1;

EXPLAIN SYNTAX run_query_tree_passes = 1 SELECT * FROM t;

EXPLAIN QUERY TREE SELECT id, value FROM test_table;

EXPLAIN PLAN SELECT 1;

EXPLAIN json = 1, description = 0 SELECT 1 UNION ALL SELECT 2 FORMAT TSVRaw;

EXPLAIN actions = 1, compact = 0 SELECT sum(number) FROM numbers(10) GROUP BY number % 4;

EXPLAIN PLAN indexes = 1 SELECT * FROM t WHERE x = 1 SETTINGS use_query_condition_cache = 0;

EXPLAIN PIPELINE header = 1, graph = 1 SELECT sum(number) FROM numbers_mt(100000) GROUP BY number % 4;

EXPLAIN ANALYZE SELECT number % 10 AS k, count() FROM numbers_mt(1000000) GROUP BY k;

EXPLAIN ESTIMATE SELECT * FROM ttt;

EXPLAIN WHATIF empirical = 0 SELECT * FROM t WHERE b < 10;

EXPLAIN SUBSTRAIT SELECT id FROM t WHERE value > 2 FORMAT TSVRaw;

EXPLAIN CURRENT TRANSACTION;

EXPLAIN CURRENT TRANSACTION FORMAT TSVRaw;

EXPLAIN TABLE OVERRIDE mysql('127.0.0.1:3306', 'db', 'tbl', 'root', 'clickhouse')
PARTITION BY toYYYYMM(assumeNotNull(created));

EXPLAIN TABLE OVERRIDE postgresql('localhost:5432', 'db', 'tbl', 'user', 'pass')
COLUMNS (id UInt64, created DateTime)
ORDER BY id
PRIMARY KEY id;

EXPLAIN QUERY TREE passes = -1 SELECT 1;

EXPLAIN TABLE OVERRIDE mysql('127.0.0.1:3306', 'db', 'tbl', 'root', 'clickhouse')
ORDER BY toYYYYMM(created)
SAMPLE BY intHash32(id)
TTL created + INTERVAL 1 MONTH
FORMAT TSVRaw;

EXPLAIN TABLE OVERRIDE mysql('127.0.0.1:3306', 'db', 'tbl', 'root', 'clickhouse')
ORDER BY (id, created);

EXPLAIN TABLE OVERRIDE mysql('127.0.0.1:3306', 'db', 'tbl', 'root', 'clickhouse')
ORDER BY tuple();
