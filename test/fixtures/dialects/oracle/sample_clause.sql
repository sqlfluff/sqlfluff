SELECT COUNT(*) * 10 FROM orders SAMPLE (10);

SELECT COUNT(*) * 10 FROM orders SAMPLE (10) SEED (1);

SELECT * FROM orders SAMPLE BLOCK (0.5) SEED (42);

SELECT o.order_id
FROM orders SAMPLE (10) o
INNER JOIN customers c ON o.customer_id = c.customer_id;

SELECT * FROM sales PARTITION (sales_q2_2000) SAMPLE (5) s WHERE s.amount_sold > 100;

SELECT sample.id FROM orders sample;
