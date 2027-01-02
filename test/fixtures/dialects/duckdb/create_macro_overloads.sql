CREATE MACRO add_x(a, b) AS a + b, (a, b, c) AS a + b + c;

CREATE OR REPLACE MACRO is_maximal
    (a TINYINT) AS a = 2^7 - 1,
    (a INT) AS a = 2^31 - 1;

CREATE FUNCTION main.greet() AS 'Hello',
    (name, greeting := 'Hello') AS concat(greeting, ' ', name),
    (a, b, c) AS (SELECT max(x) FROM tbl);

-- The queries of table macros have to be bracketed.
CREATE TEMP MACRO tbl_range(n) AS TABLE (SELECT * FROM range(n)),
    (start, stop) AS TABLE (FROM range(start, stop)),
    (start, stop, step) AS TABLE (
        WITH r AS (SELECT * FROM range(start, stop, step))

        SELECT * FROM r
    );
