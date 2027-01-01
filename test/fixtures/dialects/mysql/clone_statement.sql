CLONE LOCAL DATA DIRECTORY = '/path/to/clone_dir';

CLONE LOCAL DATA DIRECTORY '/path/to/clone_dir';

CLONE INSTANCE FROM 'user'@'example.com':3306 IDENTIFIED BY 'password';

CLONE INSTANCE FROM 'user'@'example.com':3306
IDENTIFIED BY 'password'
DATA DIRECTORY = '/path/to/clone_dir'
REQUIRE SSL;

CLONE INSTANCE FROM 'user'@'example.com':3306
IDENTIFIED BY 'password'
REQUIRE NO SSL;
