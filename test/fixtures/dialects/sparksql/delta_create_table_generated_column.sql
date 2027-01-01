-- Generation expressions which are not function calls
-- https://docs.delta.io/delta-batch/#use-generated-columns
CREATE TABLE events (
    id BIGINT,
    event_time TIMESTAMP,
    total BIGINT GENERATED ALWAYS AS (id + 1),
    event_date DATE GENERATED ALWAYS AS (event_time::DATE),
    size_band STRING GENERATED ALWAYS AS (
        CASE WHEN id > 100 THEN 'big' ELSE 'small' END
    ),
    bucket BIGINT GENERATED ALWAYS AS (id % 10)
)
USING DELTA;
