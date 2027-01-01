SET PASSWORD = PASSWORD('some password');

SET PASSWORD FOR 'bob'@'%.loc.gov' = PASSWORD('newpass');

SET PASSWORD FOR 'bob'@'localhost' = OLD_PASSWORD('newpass');

SET PASSWORD FOR 'bob'@'localhost' = '*D7B8F5FC4AE7CF5D2B9B6D5A7B9D5C2F7A1E3C5B';
