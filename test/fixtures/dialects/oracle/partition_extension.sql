SELECT * FROM sales PARTITION (sales_q2_2000);

SELECT s.amount_sold
FROM sales PARTITION (sales_q2_2000) s
WHERE s.amount_sold > 1500;

SELECT * FROM sh.sales SUBPARTITION (sales_q2_2000_east);

SELECT * FROM sales PARTITION FOR (DATE '2000-04-01', 10);

SELECT s.prod_id, c.cust_id
FROM sales PARTITION (sales_q1_2000) s
INNER JOIN customers SUBPARTITION FOR ('east') c ON s.cust_id = c.cust_id;

SELECT * FROM sales PARTITION (sales_q2_2000) AS OF TIMESTAMP SYSDATE - 1 s;

INSERT INTO sales PARTITION (sales_q2_2000) (prod_id, cust_id) VALUES (1, 2);

INSERT INTO sales PARTITION (sales_q2_2000) SELECT * FROM new_sales;

UPDATE sales PARTITION (sales_q1_2000) s SET s.promo_id = 494 WHERE s.amount_sold > 1000;

DELETE FROM sales PARTITION (sales_q1_1998) WHERE amount_sold > 1000;
