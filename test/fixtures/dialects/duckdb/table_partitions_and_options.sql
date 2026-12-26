-- Partitions, sort order and options of a new table.
CREATE TABLE events (id BIGINT, region VARCHAR) PARTITIONED BY (region);

CREATE TABLE my_catalog.default.events (
    event_id BIGINT,
    user_id BIGINT,
    event_time TIMESTAMP
) PARTITIONED BY (day(event_time), bucket(16, user_id));

CREATE TABLE events (id BIGINT, region VARCHAR) SORTED BY (id, region);

CREATE TABLE events (id BIGINT, region VARCHAR)
SORTED BY (id) PARTITIONED BY (region);

CREATE TABLE audit (id BIGINT, name VARCHAR) WITH (
    'delta.enableDeletionVectors' = 'true',
    'format-version' = 2,
    location = 's3://bucket/audit',
    "write.delete.mode" = 'merge-on-read',
    write.update.mode = 'merge-on-read'
);

-- The clauses come before the query of a CREATE TABLE AS.
CREATE TABLE sales PARTITIONED BY (region) WITH (format = 'csv', delimiter = '|')
AS SELECT * FROM read_parquet('sales/*.parquet');

CREATE OR REPLACE TABLE sales WITH ('format-version' = 3) AS FROM old_sales;

-- Changing them.
ALTER TABLE events SET PARTITIONED BY (month(event_time));
ALTER TABLE events RESET PARTITIONED BY;
ALTER TABLE events SET SORTED BY (event_time DESC NULLS LAST, id);
ALTER TABLE events RESET SORTED BY;
ALTER TABLE events SET ('write.update.mode' = 'merge-on-read', owner = 'me');
ALTER TABLE IF EXISTS events RESET ('write.update.mode', owner);

-- The new keywords remain valid column names.
SELECT partitioned, sorted FROM tbl;
