SELECT
    customer_id,
    order_date,
    amount,
    ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY amount DESC) AS rn
FROM orders
WHERE order_date >= '2024-01-01'
GROUP BY customer_id, order_date, amount
HAVING SUM(amount) > 100
QUALIFY rn = 1
ORDER BY customer_id;

-- QUALIFY straight after FROM, and after GROUP BY, must not be taken as a table alias
SELECT k, ROW_NUMBER() OVER (ORDER BY k) AS rn
FROM t
QUALIFY rn = 1;

SELECT a, COUNT(*) AS c
FROM t
GROUP BY a
QUALIFY c > 1;
