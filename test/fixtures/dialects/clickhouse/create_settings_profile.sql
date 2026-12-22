CREATE SETTINGS PROFILE max_memory_usage_profile
SETTINGS max_memory_usage = 100000001 MIN 90000000 MAX 110000000
TO robin;

CREATE SETTINGS PROFILE OR REPLACE p
    SETTINGS max_execution_time = 10, enable_lazy_columns_replication = 1;

CREATE SETTINGS PROFILE IF NOT EXISTS p1, p2 ON CLUSTER my_cluster
    SETTINGS readonly = 1 CONST, max_threads MIN = 1 MAX = 8 WRITABLE
    TO ALL EXCEPT admin;

CREATE PROFILE p IN local_directory
    SETTINGS INHERIT 'default', use_query_cache = 1 CHANGEABLE_IN_READONLY
    TO NONE;

CREATE SETTINGS PROFILE p SETTINGS PROFILE base_profile, max_threads = 4 READONLY TO ALL;
