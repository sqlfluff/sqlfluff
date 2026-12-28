-- This file tests CREATE USER with/without IDENTIFIED BY for ClickHouse dialect
-- sqlfluff:dialect:clickhouse

CREATE USER new_user IDENTIFIED BY 'secret';
CREATE USER another_user IDENTIFIED WITH sha256_password BY 'hash';

CREATE USER yet_another_user;

-- Names can also be written as strings
CREATE USER 'john';
CREATE USER 'john' IDENTIFIED BY 'secret';

CREATE USER IF NOT EXISTS mira, robin ON CLUSTER my_cluster NOT IDENTIFIED;

CREATE USER OR REPLACE john IDENTIFIED WITH ldap SERVER 'my_ldap_server';

CREATE USER user1 IDENTIFIED WITH plaintext_password BY '1', bcrypt_password BY '2';

CREATE USER user2 IDENTIFIED WITH sha256_hash BY 'hash' SALT 'salt' VALID UNTIL '2027-01-01';

CREATE USER user3 IDENTIFIED WITH kerberos REALM 'EXAMPLE.COM';

CREATE USER user4 IDENTIFIED WITH ssl_certificate CN 'mysite.com:user', 'other.com:user';

CREATE USER user5 IDENTIFIED WITH ssh_key BY KEY 'AAAAC3Nza' TYPE 'ssh-ed25519';

CREATE USER user6 IDENTIFIED WITH http SERVER 'basic_server' SCHEME 'Basic';

CREATE USER user7 IDENTIFIED WITH no_password;

CREATE USER mira HOST IP '127.0.0.1' IDENTIFIED WITH sha256_password BY 'qwerty';

CREATE USER bob HOST LOCAL, IP '10.0.0.0/8', '192.168.0.0/16', LIKE '%.example.com';

CREATE USER alice HOST ANY VALID FOR INTERVAL 30 DAY IN local_directory;

CREATE USER john ROLE role1, role2 DEFAULT ROLE ALL EXCEPT role2;

CREATE USER john GRANTEES ANY EXCEPT jack DEFAULT DATABASE database1;

CREATE USER john SETTINGS max_memory_usage = 100000 READONLY, PROFILE 'default';
