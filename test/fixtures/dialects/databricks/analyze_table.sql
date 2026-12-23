-- ANALYZE TABLE ... COMPUTE [ DELTA ] STATISTICS.
-- https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-aux-analyze-table
ANALYZE TABLE main.school_db.students COMPUTE DELTA STATISTICS;

ANALYZE TABLE students COMPUTE DELTA STATISTICS NOSCAN;

ANALYZE TABLE students COMPUTE DELTA STATISTICS FOR COLUMNS name, student_id;

ANALYZE TABLE students COMPUTE DELTA STATISTICS FOR ALL COLUMNS;

ANALYZE TABLE students COMPUTE STATISTICS FOR ALL COLUMNS;

-- `DELTA` is not reserved, so a table may still be named delta.
ANALYZE TABLE delta COMPUTE STATISTICS;
