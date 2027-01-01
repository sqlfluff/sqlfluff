-- ONLY in FROM clauses, which leaves out tables that inherit from the named table

SELECT * FROM ONLY customers;

SELECT * FROM ONLY sales.customers AS c;

SELECT c.id FROM ONLY customers c WHERE c.id = 1;

-- With brackets, ONLY is still a keyword and not a function name
SELECT * FROM ONLY (customers);

SELECT * FROM orders, ONLY customers;

SELECT *
FROM orders
INNER JOIN ONLY customers ON orders.customer_id = customers.id;

SELECT * FROM ONLY customers TABLESAMPLE SYSTEM (10);

UPDATE orders SET email = customers.email
FROM ONLY customers
WHERE orders.customer_id = customers.id;

DELETE FROM orders
USING ONLY customers
WHERE orders.customer_id = customers.id;
