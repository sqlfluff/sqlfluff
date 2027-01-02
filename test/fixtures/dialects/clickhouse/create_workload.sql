CREATE WORKLOAD all SETTINGS max_concurrent_threads = 16;

CREATE WORKLOAD production IN all SETTINGS weight = 3;

CREATE WORKLOAD development IN all;

CREATE OR REPLACE WORKLOAD production IN all SETTINGS weight = 9, priority = 1;

CREATE WORKLOAD IF NOT EXISTS admin ON CLUSTER my_cluster IN all
    SETTINGS max_bytes_per_second = 1000000 FOR network_read, priority = -1;
