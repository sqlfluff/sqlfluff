-- https://trino.io/docs/current/sql/prepare.html
PREPARE my_select1 FROM
SELECT * FROM nation;

PREPARE my_select2 FROM
SELECT name FROM nation WHERE regionkey = ? AND nationkey < ?;

PREPARE my_insert FROM
INSERT INTO cities VALUES (?, ?);

PREPARE my_update FROM
UPDATE nation SET name = ? WHERE nationkey = ?;

PREPARE my_page FROM
SELECT coalesce(name, ?) AS name, ? AS label
FROM nation
WHERE regionkey IN (?, ?) AND nationkey BETWEEN ? AND ?
ORDER BY name
OFFSET ?
LIMIT ?;

-- https://trino.io/docs/current/sql/execute.html
EXECUTE my_select1;

EXECUTE my_select2 USING 1, 3;

EXECUTE my_insert USING 'Warsaw', DATE '2024-01-01';

-- https://trino.io/docs/current/sql/execute-immediate.html
EXECUTE IMMEDIATE
'SELECT name FROM nation';

EXECUTE IMMEDIATE
'SELECT name FROM nation WHERE regionkey = ? and nationkey < ?'
USING 1, 3;

-- https://trino.io/docs/current/sql/deallocate-prepare.html
DEALLOCATE PREPARE my_select1;
