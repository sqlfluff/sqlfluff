-- Basic STRAIGHT_JOIN with ON condition
SELECT * FROM a STRAIGHT_JOIN b ON a.id = b.id;

-- STRAIGHT_JOIN without ON condition
SELECT * FROM a STRAIGHT_JOIN b;

-- Multiple chained STRAIGHT_JOIN clauses
SELECT * FROM a STRAIGHT_JOIN b ON a.id = b.id STRAIGHT_JOIN c ON b.id = c.id;

-- STRAIGHT_JOIN with subquery table factor and alias
SELECT * FROM a STRAIGHT_JOIN (SELECT 1 AS id) AS b ON a.id = b.id;

-- STRAIGHT_JOIN with table aliases
SELECT * FROM table_a AS a STRAIGHT_JOIN table_b AS b ON a.id = b.id;

-- STRAIGHT_JOIN combined with another join type
SELECT * FROM a STRAIGHT_JOIN b ON a.id = b.id LEFT JOIN c ON b.id = c.id;
