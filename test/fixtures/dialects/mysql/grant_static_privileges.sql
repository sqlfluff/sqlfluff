GRANT ALTER ON db1.* TO 'app'@'%';
GRANT ALTER ROUTINE ON db1.* TO 'app'@'%';
GRANT ALTER ROUTINE, EXECUTE ON PROCEDURE db1.proc1 TO 'app'@'%';
GRANT CREATE TABLESPACE ON *.* TO 'app'@'%';
GRANT CREATE TEMPORARY TABLES ON db1.* TO 'app'@'%';
GRANT DROP ON db1.t1 TO 'app'@'%';
GRANT DROP ROLE ON *.* TO 'app'@'%';
GRANT EVENT ON db1.* TO 'app'@'%';
GRANT FILE ON *.* TO 'app'@'%';
GRANT GRANT OPTION ON db1.* TO 'app'@'%';
GRANT INDEX ON db1.* TO 'app'@'%';
GRANT LOCK TABLES ON db1.* TO 'app'@'%';
GRANT PROCESS ON *.* TO 'app'@'%';
GRANT RELOAD ON *.* TO 'app'@'%';
GRANT REPLICATION CLIENT ON *.* TO 'app'@'%';
GRANT REPLICATION SLAVE ON *.* TO 'app'@'%';
GRANT SHOW DATABASES ON *.* TO 'app'@'%';
GRANT SHOW VIEW ON db1.* TO 'app'@'%';
GRANT SHUTDOWN ON *.* TO 'app'@'%';
GRANT SUPER ON *.* TO 'app'@'%';

-- A typical backup account
GRANT SELECT, RELOAD, PROCESS, LOCK TABLES, REPLICATION CLIENT, SHOW VIEW, EVENT, TRIGGER
ON *.* TO 'backup'@'localhost';

-- A typical application account
GRANT SELECT (a, b), INSERT, CREATE, DROP, INDEX, ALTER, CREATE VIEW ON db1.t1
TO 'app'@'%' WITH GRANT OPTION;
