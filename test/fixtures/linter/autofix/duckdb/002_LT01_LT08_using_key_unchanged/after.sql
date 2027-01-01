WITH RECURSIVE tbl (a, b) USING KEY (a) AS (
    SELECT 1, 2
)

SELECT * FROM tbl
