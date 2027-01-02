OPTIMIZE iceberg_table REWRITE DATA USING BIN_PACK;

OPTIMIZE my_database.iceberg_table REWRITE DATA USING BIN_PACK
WHERE category = 'c1';

OPTIMIZE iceberg_table REWRITE DATA USING BIN_PACK
WHERE year = 2024 AND month IN (1, 2);
