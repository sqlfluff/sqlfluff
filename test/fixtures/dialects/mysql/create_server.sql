CREATE SERVER s
FOREIGN DATA WRAPPER mysql
OPTIONS (USER 'Remote', HOST '198.51.100.106', DATABASE 'test');

CREATE SERVER fedlink
FOREIGN DATA WRAPPER mysql
OPTIONS (
    HOST 'remote_host',
    DATABASE 'federated',
    USER 'fed_user',
    PASSWORD 'secret',
    SOCKET '/tmp/mysql.sock',
    OWNER 'root',
    PORT 9306
);

CREATE SERVER `my server` FOREIGN DATA WRAPPER `mysql` OPTIONS (HOST 'h');

CREATE SERVER 's' FOREIGN DATA WRAPPER 'mysql' OPTIONS (PORT 3306);
