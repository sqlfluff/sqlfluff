-- ANALYZE TABLE ... DROP STATISTICS.
-- https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-aux-analyze-drop-statistics
ANALYZE TABLE students DROP STATISTICS;

ANALYZE TABLE main.school_db.students DROP STATISTICS;

ANALYZE TABLE students DROP MANUAL STATISTICS;

ANALYZE TABLE students DROP AUTO STATISTICS;

ANALYZE TABLE students DROP ALL STATISTICS;
