SELECT * FROM tbl AT (VERSION => 3);

SELECT * FROM tbl AT (TIMESTAMP => now() - INTERVAL '1 week');

-- The clause follows the alias
SELECT * FROM db.main.tbl AS t AT (VERSION => 3);

SELECT new.id
FROM tbl AS new
LEFT JOIN tbl AS old AT (TIMESTAMP => TIMESTAMP '2025-01-01 00:00:00')
    ON new.id = old.id;

FROM tbl AT (VERSION => 3) TABLESAMPLE 10%;

SELECT * FROM tbl EXCEPT SELECT * FROM tbl AT (VERSION => 3 - 1);
