PREPARE query_person AS
SELECT *
FROM person
WHERE starts_with(name, ?)
  AND age >= ?;

PREPARE query_person AS
SELECT *
FROM person
WHERE starts_with(name, $name_start_letter)
  AND age >= $minimum_age;

SELECT ?, $limit_value FROM t LIMIT ?;

INSERT INTO person VALUES (?, ?);

UPDATE person SET age = $age WHERE name = ?;

EXECUTE query_person('B', 40);

EXECUTE query_person(name_start_letter := 'B', minimum_age := 40);
