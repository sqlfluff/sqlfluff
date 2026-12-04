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
