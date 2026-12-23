ALTER TABLE example_table MODIFY SETTING max_block_size = 10000;

ALTER TABLE example_table MODIFY SETTING max_part_loading_threads=8, max_parts_in_total=50000;

ALTER TABLE example_table RESET SETTING max_part_loading_threads;

ALTER TABLE example_table RESET SETTING max_part_loading_threads, max_parts_in_total;

ALTER TABLE example_table ON CLUSTER my_cluster MODIFY SETTING max_block_size = 10000;

SELECT setting FROM example_table;
