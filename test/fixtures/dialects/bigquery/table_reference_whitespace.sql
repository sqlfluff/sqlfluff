SELECT * FROM project . dataset . tbl;

SELECT * FROM dataset . tbl AS t;

SELECT * FROM `project` . `dataset` . `tbl`;

SELECT * FROM my-project . dataset . tbl;

SELECT * FROM project
    . dataset
    . tbl;

SELECT * FROM project /* project */ . dataset /* dataset */ . tbl;

SELECT t.id
FROM project . dataset . tbl AS t
JOIN project . dataset . other AS o ON t.id = o.id;

CREATE TABLE project . dataset . tbl (id INT64);
