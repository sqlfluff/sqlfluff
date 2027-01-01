-- ROWS FROM runs several functions side by side and returns them as one table

SELECT * FROM ROWS FROM (generate_series(1, 3));

SELECT * FROM ROWS FROM (generate_series(1, 3), generate_series(1, 5));

SELECT * FROM ROWS FROM (generate_series(1, 3)) WITH ORDINALITY;

SELECT x.a, x.b, x.n
FROM ROWS FROM (
    generate_series(1, 3),
    generate_series(1, 5)
) WITH ORDINALITY AS x (a, b, n);

-- Each function can have its own column definition list
SELECT *
FROM ROWS FROM (
    json_to_recordset('[{"a": 1, "b": "x"}]') AS (a integer, b text),
    generate_series(1, 3)
) AS x (a, b, c);

SELECT * FROM orders, LATERAL ROWS FROM (unnest(orders.items)) AS i;

SELECT *
FROM orders
INNER JOIN LATERAL ROWS FROM (unnest(orders.items)) AS i ON true;

-- Without ROWS FROM, rows is still a normal table or function name
SELECT * FROM rows;

SELECT * FROM rows(1);
