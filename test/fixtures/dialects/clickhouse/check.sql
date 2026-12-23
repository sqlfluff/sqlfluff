CHECK TABLE test_table;

CHECK TABLE db.test_table;

CHECK TABLE t0 PARTITION ID '201003'
FORMAT PrettyCompactMonoBlock
SETTINGS check_query_single_value_result = 0;

CHECK TABLE t0 PARTITION 201003;

CHECK TABLE t0 PART '201003_7_7_0'
FORMAT PrettyCompactMonoBlock
SETTINGS check_query_single_value_result = 0;

CHECK TABLE t0 SETTINGS check_query_single_value_result = 1;

CHECK ALL TABLES;

CHECK ALL TABLES
FORMAT PrettyCompactMonoBlock
SETTINGS check_query_single_value_result = 0;

CHECK DATABASE datalake;

CHECK GRANT SELECT(col1) ON table_1;

CHECK GRANT SELECT, INSERT ON db.table_1;

CHECK GRANT ALTER DELETE ON db.*;

CHECK GRANT SELECT ON *.*;
