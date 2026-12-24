SELECT
    customers.id,
    CASE
        WHEN customers.kind = 1 THEN 'new'
        ELSE CASE WHEN customers.kind = 2 THEN 'old' ELSE 'other' -- the rest
        END END AS kind
FROM customers
INNER JOIN orders -- all orders
    AS o ON customers.id = 5
