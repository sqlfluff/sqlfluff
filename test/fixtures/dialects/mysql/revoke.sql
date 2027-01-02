REVOKE INSERT ON *.* FROM 'jeffrey'@'localhost';
REVOKE SELECT (a), INSERT (a, b) ON db1.t1 FROM 'app'@'%';
REVOKE EXECUTE ON PROCEDURE db1.proc1 FROM 'app'@'%';

-- Every privilege, with no object
REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'app'@'%';
REVOKE ALL, GRANT OPTION FROM app, 'app2'@'%';

-- Roles
REVOKE reader FROM app;
REVOKE monitor FROM app;
REVOKE reader, writer FROM app;
REVOKE 'role1', 'role2' FROM 'user1'@'localhost', 'user2'@'localhost';
REVOKE 'reader'@'%', `writer`@`%` FROM CURRENT_USER();

-- Proxy users
REVOKE PROXY ON 'admin'@'localhost' FROM 'proxy_user'@'%';
REVOKE PROXY ON ''@'' FROM 'app'@'localhost', 'app2'@'localhost';

-- IF EXISTS and IGNORE UNKNOWN USER
REVOKE IF EXISTS SELECT ON test.t1 FROM jerry@localhost;
REVOKE SELECT ON test.t1 FROM jerry@localhost IGNORE UNKNOWN USER;
REVOKE IF EXISTS ALL PRIVILEGES, GRANT OPTION FROM 'app'@'%' IGNORE UNKNOWN USER;
REVOKE IF EXISTS PROXY ON 'admin'@'localhost' FROM 'app'@'%' IGNORE UNKNOWN USER;
REVOKE IF EXISTS 'reader', 'writer' FROM 'app'@'%' IGNORE UNKNOWN USER;
