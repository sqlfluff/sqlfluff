-- CREATE VIEW with WITH READ ONLY
CREATE VIEW emp_ro_v AS
SELECT employee_id, last_name
FROM employees
WITH READ ONLY;

-- CREATE VIEW with WITH READ ONLY CONSTRAINT
CREATE OR REPLACE VIEW emp_ro_named_v AS
SELECT employee_id, last_name
FROM employees
WITH READ ONLY CONSTRAINT emp_ro_v_ro;

-- CREATE VIEW with WITH CHECK OPTION
CREATE VIEW emp_chk_v AS
SELECT employee_id, last_name, department_id
FROM employees
WHERE department_id = 10
WITH CHECK OPTION;

-- CREATE VIEW with WITH CHECK OPTION CONSTRAINT
CREATE OR REPLACE FORCE VIEW emp_chk_named_v AS
SELECT employee_id, last_name, department_id
FROM employees
WHERE department_id = 10
WITH CHECK OPTION CONSTRAINT emp_chk_v_ck;

-- CREATE VIEW with UNION ALL and WITH READ ONLY
CREATE VIEW emp_union_v AS
SELECT employee_id FROM employees_a
UNION ALL
SELECT employee_id FROM employees_b
WITH READ ONLY;

-- CREATE VIEW with CTE and WITH READ ONLY
CREATE VIEW emp_cte_v AS
WITH active_emp AS (
    SELECT employee_id, last_name FROM employees WHERE active = 1
)
SELECT employee_id, last_name FROM active_emp
WITH READ ONLY;

-- CREATE VIEW with parenthesized subquery and WITH READ ONLY
CREATE VIEW emp_paren_v AS (
    SELECT employee_id, last_name FROM employees
)
WITH READ ONLY;

-- CREATE VIEW with WITH READ ONLY terminated by SQL*Plus slash
CREATE OR REPLACE VIEW emp_slash_v AS
SELECT employee_id, last_name
FROM employees
WITH READ ONLY
/

-- Lowercase subquery_restriction_clause
create view emp_lower_v as
select employee_id from employees
with read only constraint emp_lower_ro;

-- SELECT from inline view with subquery_restriction_clause
SELECT *
FROM (
    SELECT employee_id, department_id
    FROM employees
    WHERE department_id = 10
    WITH READ ONLY
);

SELECT e.employee_id
FROM (
    SELECT employee_id, department_id
    FROM employees
    WHERE department_id = 10
    WITH READ ONLY CONSTRAINT inline_ro_c
) e;

SELECT *
FROM (
    SELECT employee_id, department_id
    FROM employees
    WHERE department_id = 10
    WITH CHECK OPTION
);

SELECT e.employee_id
FROM (
    SELECT employee_id, department_id
    FROM employees
    WHERE department_id = 10
    WITH CHECK OPTION CONSTRAINT inline_chk_c
) e;

SELECT *
FROM (
    SELECT employee_id FROM employees_a
    UNION ALL
    SELECT employee_id FROM employees_b
    WITH READ ONLY
) sub;

-- INSERT into inline view with subquery_restriction_clause
INSERT INTO (
    SELECT employee_id, last_name, department_id
    FROM employees
    WHERE department_id = 10
    WITH CHECK OPTION
)
VALUES (100, 'Smith', 10);

INSERT INTO (
    SELECT employee_id, last_name, department_id
    FROM employees
    WHERE department_id = 10
    WITH CHECK OPTION CONSTRAINT ins_chk_c
)
VALUES (101, 'Jones', 10);

INSERT INTO (
    SELECT employee_id, last_name
    FROM employees
    WITH READ ONLY
)
VALUES (102, 'Brown');

INSERT INTO (
    SELECT employee_id, last_name
    FROM employees
    WITH READ ONLY CONSTRAINT ins_ro_c
)
VALUES (103, 'Taylor');

-- UPDATE inline view with subquery_restriction_clause
UPDATE (
    SELECT salary, department_id
    FROM employees
    WHERE department_id = 10
    WITH CHECK OPTION
)
SET salary = salary * 1.1;

UPDATE (
    SELECT salary, department_id
    FROM employees
    WHERE department_id = 10
    WITH CHECK OPTION CONSTRAINT upd_chk_c
) e
SET e.salary = e.salary * 1.1;

UPDATE (
    SELECT salary
    FROM employees
    WITH READ ONLY
)
SET salary = 0;

UPDATE (SELECT sal, comm FROM emp WHERE deptno = 20 WITH READ ONLY)
SET sal = sal * 1.1;

UPDATE (
    SELECT salary
    FROM employees
    WITH READ ONLY CONSTRAINT upd_ro_c
) e
SET e.salary = 0
WHERE e.salary > 100;

-- DELETE from inline view with subquery_restriction_clause
DELETE FROM (
    SELECT employee_id, department_id
    FROM employees
    WHERE department_id = 10
    WITH READ ONLY
);

DELETE FROM (
    SELECT employee_id, department_id
    FROM employees
    WHERE department_id = 10
    WITH READ ONLY CONSTRAINT del_ro_c
) e
WHERE e.employee_id = 100;

DELETE (
    SELECT employee_id, department_id
    FROM employees
    WHERE department_id = 10
    WITH CHECK OPTION
);

DELETE (
    SELECT employee_id, department_id
    FROM employees
    WHERE department_id = 10
    WITH CHECK OPTION CONSTRAINT del_chk_c
)
WHERE employee_id = 100;
