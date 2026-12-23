SET PASSWORD = 'auth_string';

SET PASSWORD FOR 'jeffrey'@'localhost' = 'auth_string';

SET PASSWORD FOR 'bob'@'%.example.org' = 'auth_string';

SET PASSWORD FOR CURRENT_USER() = 'auth_string';

SET PASSWORD TO RANDOM;

SET PASSWORD FOR 'jeffrey'@'localhost' TO RANDOM;

SET PASSWORD = 'auth_string' REPLACE 'current_auth_string';

SET PASSWORD FOR 'jeffrey'@'localhost' = 'auth_string' RETAIN CURRENT PASSWORD;

SET PASSWORD = 'auth_string' REPLACE 'current_auth_string' RETAIN CURRENT PASSWORD;

SET PASSWORD FOR 'jeffrey'@'localhost' TO RANDOM RETAIN CURRENT PASSWORD;

SET PASSWORD FOR jeffrey = 'auth_string';
