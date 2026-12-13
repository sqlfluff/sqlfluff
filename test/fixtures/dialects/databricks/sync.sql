-- SYNC. https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-aux-sync
SYNC TABLE main.default.t FROM hive_metastore.default.t;

SYNC SCHEMA main.s AS EXTERNAL FROM hive_metastore.s;

SYNC TABLE main.default.t FROM hive_metastore.default.t SET OWNER `u` DRY RUN;

SYNC SCHEMA main.s FROM hive_metastore.s SET OWNER `u`;

SYNC TABLE main.t AS EXTERNAL FROM hive_metastore.t;
