EXPORT TABLE department TO 'hdfs_exports_location/department';

EXPORT TABLE employee PARTITION (emp_country = 'in', emp_state = 'ka') TO 'hdfs_exports_location/employee';

EXPORT TABLE department TO 'hdfs_exports_location/department' FOR REPLICATION ('repl_1');

IMPORT FROM 'hdfs_exports_location/department';

IMPORT TABLE imported_dept FROM 'hdfs_exports_location/department';

IMPORT TABLE employee PARTITION (emp_country="us", emp_state="tn") FROM 'hdfs_exports_location/employee';

IMPORT TABLE department FROM 'hdfs_exports_location/department'
LOCATION 'import_target_location/department';

IMPORT EXTERNAL TABLE department FROM 'hdfs_exports_location/department';
