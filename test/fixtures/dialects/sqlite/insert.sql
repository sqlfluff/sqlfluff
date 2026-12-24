INSERT INTO t1 VALUES (1, 2, 3), (4, 5, 6);

INSERT INTO t1 (a, b, c) VALUES (1, 2, 3), (4, 5, 6);

INSERT OR ABORT INTO t1 (a, b, c) VALUES (1, 2, 3), (4, 5, 6);

INSERT OR FAIL INTO t1 (a, b, c) VALUES (1, 2, 3), (4, 5, 6);

INSERT OR IGNORE INTO t1 (a, b, c) VALUES (1, 2, 3), (4, 5, 6);

INSERT OR REPLACE INTO t1 (a, b, c) VALUES (1, 2, 3), (4, 5, 6);

REPLACE INTO t1 (a, b, c) VALUES (1, 2, 3), (4, 5, 6);

INSERT OR ROLLBACK INTO t1 (a, b, c) VALUES (1, 2, 3), (4, 5, 6);

INSERT INTO t1
SELECT * FROM (SELECT
    c,
    c + d AS e
    FROM t2) AS dt;

INSERT INTO t1 DEFAULT VALUES;

INSERT INTO t1 (a, b, c) DEFAULT VALUES;

INSERT INTO t1 (a, b, c) DEFAULT VALUES RETURNING *;

INSERT INTO t1 (a, b, c) DEFAULT VALUES RETURNING a foo;

INSERT INTO t1 (a, b, c) DEFAULT VALUES RETURNING a AS foo, *;

INSERT INTO t1 (a, b, c) DEFAULT VALUES RETURNING a AS foo;

INSERT INTO users (name, email) VALUES (1, 2) RETURNING *;

INSERT INTO counters AS tally (id, n) VALUES (1, 2)
ON CONFLICT (id) DO UPDATE SET n = tally.n + excluded.n;

REPLACE INTO counters AS "target row" VALUES (2, 3);
