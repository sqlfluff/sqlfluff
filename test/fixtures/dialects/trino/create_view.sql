CREATE VIEW test AS
SELECT
    orderkey,
    orderstatus,
    totalprice / 2 AS half
FROM orders;

CREATE OR REPLACE VIEW test AS
SELECT
    orderkey,
    orderstatus,
    totalprice / 4 AS quarter
FROM orders;

CREATE VIEW IF NOT EXISTS test AS
SELECT orderkey
FROM orders;

CREATE VIEW test_with_comment
COMMENT 'A view to keep track of orders.'
AS
SELECT
    orderkey,
    orderstatus,
    totalprice
FROM orders;

CREATE VIEW test_definer
SECURITY DEFINER
AS
SELECT orderkey
FROM orders;

CREATE VIEW test_invoker
SECURITY INVOKER
AS
SELECT orderkey
FROM orders;

CREATE OR REPLACE VIEW orders_by_date
COMMENT 'Summary of orders by date'
SECURITY INVOKER
AS
SELECT
    orderdate,
    sum(totalprice) AS price
FROM orders
GROUP BY orderdate;
