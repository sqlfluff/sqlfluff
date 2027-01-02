-- Account names whose host isn't quoted.
-- https://dev.mysql.com/doc/refman/8.4/en/account-names.html
CREATE USER jeffrey@localhost IDENTIFIED BY 'password';
CREATE USER 'jeffrey'@localhost, `jeanne`@127.0.0.1, app@db1.example.com;
RENAME USER jeffrey@localhost TO jeff@localhost;
DROP USER IF EXISTS jeffrey@localhost, jeanne@127.0.0.1;

GRANT ALL ON *.* TO root@localhost WITH GRANT OPTION;
REVOKE SELECT ON db1.* FROM jeffrey@localhost;
SHOW GRANTS FOR jeffrey@localhost;
SET PASSWORD FOR jeffrey@localhost = 'password';

CREATE DEFINER = root@localhost VIEW v AS SELECT 1;
CREATE DEFINER=root@localhost PROCEDURE p() SELECT 1;
