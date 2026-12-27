CREATE NAMED COLLECTION foobar AS a = '1', b = '2' OVERRIDABLE;

CREATE NAMED COLLECTION foobar AS a = '1' NOT OVERRIDABLE, b = '2';

CREATE OR REPLACE NAMED COLLECTION foobar AS a = '2', c = '3';

CREATE NAMED COLLECTION IF NOT EXISTS s3_data ON CLUSTER my_cluster AS
    url = 'https://example.com/data/',
    format = 'CSV',
    port = 9000;

CREATE NAMED COLLECTION s3_creds AS `access-key` = 'abc', "secret-key" = 'xyz';
