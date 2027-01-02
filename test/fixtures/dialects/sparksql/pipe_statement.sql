-- https://spark.apache.org/docs/latest/sql-pipe-syntax.html
FROM t
|> WHERE a > 1
|> SELECT a, b
|> LIMIT 10;

FROM VALUES (1, 'x', 10), (2, 'y', 20) AS t(a, b, c)
|> SELECT a, b, c
|> EXTEND a + c AS d, a * 2 AS e
|> SET d = d * 10
|> DROP e
|> AS q
|> WHERE q.a > 0
|> ORDER BY a DESC;

FROM orders
|> AGGREGATE COUNT(*) AS n, SUM(amount) AS total GROUP BY customer_id
|> AGGREGATE GROUP BY customer_id;

FROM orders AS o
|> JOIN customers AS c ON o.customer_id = c.id
|> LEFT OUTER JOIN regions USING (region_id)
|> UNION ALL (SELECT * FROM archived_orders)
|> INTERSECT DISTINCT (FROM recent_orders |> SELECT *);

SELECT k, yr, v FROM sales
|> TABLESAMPLE (10 PERCENT)
|> PIVOT (SUM(v) AS total FOR yr IN (2024 AS y24, 2025 AS y25))
|> UNPIVOT (amount FOR year_col IN (y24, y25));

(SELECT a FROM t) AS sub
|> WHERE a IS NOT NULL;

WITH recent AS (
    FROM events
    |> WHERE event_date >= '2026-01-01'
)
SELECT * FROM (FROM recent |> SELECT user_id);

FROM t
|> AGGREGATE COUNT(*) GROUP BY k
|> AS q
|> SET n = n + 1;

-- LIMIT with OFFSET, and OFFSET on its own
FROM orders
|> ORDER BY order_id
|> LIMIT 10 OFFSET 5;

FROM orders
|> ORDER BY order_id
|> OFFSET 5;
