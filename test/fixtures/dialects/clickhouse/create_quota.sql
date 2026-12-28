CREATE QUOTA qA FOR INTERVAL 15 month MAX queries = 123 TO CURRENT_USER;

CREATE QUOTA qB FOR INTERVAL 30 minute MAX execution_time = 0.5, FOR INTERVAL 5 quarter MAX queries = 321, errors = 10 TO default;

CREATE QUOTA qC KEYED BY normalized_query_hash FOR INTERVAL 1 hour MAX queries = 100 TO default;

CREATE QUOTA qE FOR INTERVAL 1 day MAX S3GetObject = 100000, FailedQuery = 50 TO default;

CREATE QUOTA IF NOT EXISTS q1, q2 ON CLUSTER my_cluster IN local_directory
    KEYED BY client_key, user_name
    FOR RANDOMIZED INTERVAL 1 week NO LIMITS
    TO ALL EXCEPT role1, role2;

CREATE QUOTA OR REPLACE q KEYED BY ip_address IPV4_PREFIX_BITS 24 IPV6_PREFIX_BITS 64
    FOR INTERVAL 1 year TRACKING ONLY TO role1, role2;

CREATE QUOTA q NOT KEYED FOR INTERVAL 1 hour MAX read_bytes = '10G', MAX errors = 1;

CREATE QUOTA q;
