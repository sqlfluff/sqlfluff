-- ANALYZE TABLE ... DROP STATISTICS.
-- https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-aux-analyze-drop-statistics
ANALYZE TABLE students DROP STATISTICS;

ANALYZE TABLE main.school_db.students DROP STATISTICS;

ANALYZE TABLE students DROP MANUAL STATISTICS;

ANALYZE TABLE students DROP AUTO STATISTICS;

ANALYZE TABLE students DROP ALL STATISTICS;

ANALYZE TABLE customer DROP STATISTICS FOR COLUMNS name;

ANALYZE TABLE customer DROP STATISTICS FOR COLUMNS name, id;

ANALYZE TABLE customer DROP MANUAL STATISTICS FOR COLUMNS name, id, email;
