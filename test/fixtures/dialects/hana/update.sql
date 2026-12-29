UPDATE t SET a = 1;

UPDATE my_schema.t AS x SET a = 1, x.b = x.b + 1 WHERE x.a = 2;

UPDATE t x SET a = DEFAULT;

UPDATE TOP 100 t SET a = 1 WHERE a = 2;

UPDATE t FROM t, u SET b = u.b WHERE t.a = u.a;

UPDATE t SET b = u.b FROM t, u WHERE t.a = u.a;

UPDATE t SET (a, b) = (SELECT c, d FROM u WHERE u.a = t.a) WHERE a > 1;

UPDATE t SET a = (SELECT MAX(c) FROM u);

UPDATE t PARTITION (1) SET a = 1;

UPDATE t AS x PARTITION (1) SET a = 1;

UPDATE t FOR PORTION OF APPLICATION_TIME FROM '2024-01-01' TO '2024-02-01' SET a = 1;

UPDATE t SET a = 1 WHERE a = 2 WITH HINT (NO_CS_JOIN);
