-- Skip the first rows of a LIMIT.
SELECT
    name,
    age
FROM person ORDER BY name LIMIT 2 OFFSET 3;

SELECT
    name,
    age
FROM person ORDER BY name LIMIT ALL OFFSET 3;

-- A function expression as an input to OFFSET.
SELECT
    name,
    age
FROM person ORDER BY name LIMIT length('SPARK') OFFSET length('SPARK');

-- OFFSET does not need a LIMIT.
SELECT
    name,
    age
FROM person ORDER BY name OFFSET 3;

SELECT name FROM person OFFSET 3;

SELECT name FROM person AS p WHERE p.age > 18 OFFSET 3;

SELECT age FROM person GROUP BY age OFFSET 3;

SELECT age FROM person GROUP BY age HAVING age > 18 OFFSET 3;

SELECT 1 OFFSET 1;

-- After a set operator.
SELECT name FROM person
UNION
SELECT name FROM employee
ORDER BY name LIMIT 2 OFFSET 3;

SELECT name FROM person
UNION
SELECT name FROM employee
ORDER BY name OFFSET 3;

VALUES 1, 2, 3 LIMIT 1 OFFSET 1;

VALUES 1, 2, 3 OFFSET 1;

-- OFFSET is not reserved, so it is still a valid column name and alias.
SELECT offset FROM person WHERE offset > 1 ORDER BY offset OFFSET 3;

SELECT offset.name FROM person offset WHERE offset.age > 18;

SELECT name FROM person offset;
