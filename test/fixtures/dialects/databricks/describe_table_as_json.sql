DESCRIBE EXTENDED customer AS JSON;

DESCRIBE TABLE EXTENDED main.salesdb.customer AS JSON;

DESCRIBE TABLE EXTENDED customer PARTITION (state = 'AR') AS JSON;

-- `AS` is not reserved, so it may still be a column name.
DESCRIBE TABLE customer as;
