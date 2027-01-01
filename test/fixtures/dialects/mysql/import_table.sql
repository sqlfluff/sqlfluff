IMPORT TABLE FROM '/tmp/mysql-files/employees.sdi';

IMPORT TABLE FROM '/tmp/mysql-files/employees.sdi',
                  '/tmp/mysql-files/managers.sdi';

IMPORT TABLE FROM '/tmp/mysql-files/*.sdi';

IMPORT TABLE FROM "employees.sdi";
