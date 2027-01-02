-- https://cloud.google.com/bigquery/docs/reference/standard-sql/data-types#range_type
CREATE TABLE bookings (
    room_id INT64,
    stay RANGE<DATE>,
    checked_in RANGE<DATETIME>,
    billed RANGE<TIMESTAMP> NOT NULL,
    closed ARRAY<RANGE<DATE>>
);

-- https://cloud.google.com/bigquery/docs/reference/standard-sql/lexical#range_literals
SELECT RANGE<DATE> '[2020-01-01, 2020-12-31)';

SELECT RANGE<DATE> "[2020-01-01, UNBOUNDED)";

SELECT RANGE<DATETIME> '[2020-01-01 12:00:00, 2020-12-31 12:00:00)' AS open_hours;

SELECT CAST('[2020-01-01, 2020-12-31)' AS RANGE<DATE>);

SELECT room_id
FROM bookings
WHERE RANGE_CONTAINS(stay, RANGE<DATE> '[2020-01-01, 2020-01-08)');
