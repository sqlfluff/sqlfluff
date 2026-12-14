GRANT INSERT, UPDATE, DELETE, SELECT, REFERENCES ON prj_table TO prj_svc;
GRANT INSERT, UPDATE, DELETE, SELECT, REFERENCES ON prj_table TO 'prj_svc';
GRANT INSERT, UPDATE, DELETE, SELECT, REFERENCES ON prj_table TO "prj_svc";
GRANT INSERT, UPDATE, DELETE, SELECT, REFERENCES ON prj_table TO `prj_svc`;
GRANT INSERT, UPDATE, DELETE, SELECT, REFERENCES ON prj_table TO 'prj_svc'@'%';
GRANT INSERT, UPDATE, DELETE, SELECT, REFERENCES ON prj_table TO "prj_svc"@"%";
GRANT INSERT, UPDATE, DELETE, SELECT, REFERENCES ON prj_table TO `prj_svc`@`%`;
GRANT INSERT, UPDATE, DELETE, SELECT, REFERENCES ON prj_table TO `prj_svc` @`%`;
GRANT ALL ON db1.* TO 'prj_svc'@'%';
GRANT ALL PRIVILEGES ON db1.* TO 'prj_svc'@'localhost';
GRANT ALL PRIVILEGES ON *.* TO 'prj_svc'@'%';
GRANT 'role-name'@'%' TO 'user_name'@'%';
GRANT 'role-one'@'%', 'role-two'@'%' TO 'user_name'@'%';
SET DEFAULT ROLE ALL TO 'user_name'@'%';
SET DEFAULT ROLE NONE TO 'user_name'@'%';
SET DEFAULT ROLE 'role-name'@'%' TO 'user_name'@'%';
SET ROLE DEFAULT;
SET ROLE NONE;
SET ROLE ALL;
SET ROLE 'reader';
SET ROLE 'reader', 'writer';
SET ROLE 'reader'@'localhost';
SET ROLE ALL EXCEPT 'writer';
SET ROLE ALL EXCEPT 'reader'@'localhost', 'writer';

-- Proxy grants: GRANT PROXY ON user TO user
GRANT PROXY ON 'u'@'host' TO 'v'@'host';
GRANT PROXY ON ''@'' TO 'u'@'localhost';
GRANT PROXY ON 'admin'@'localhost' TO 'proxy_user'@'%' WITH GRANT OPTION;
