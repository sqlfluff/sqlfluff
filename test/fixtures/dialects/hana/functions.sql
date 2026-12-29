SELECT
    CAST(a AS NVARCHAR(10)),
    CAST(a AS DECIMAL(10, 2)),
    TO_DATE('2024-01-04', 'YYYY-MM-DD'),
    ADD_DAYS(CURRENT_DATE, -1),
    EXTRACT(YEAR FROM b),
    TRIM(LEADING 'x' FROM c),
    TRIM(c),
    LEFT(c, 2),
    RIGHT(c, 2),
    REPLACE(c, 'x', 'y'),
    CHAR(65),
    IFNULL(a, 0),
    MAP(a, 1, 'one', 'other'),
    COUNT(*),
    COUNT(DISTINCT a, b),
    STRING_AGG(c, ', ' ORDER BY c DESC),
    FIRST_VALUE(a ORDER BY b),
    ARRAY(1, 2, 3),
    my_schema.my_function(a),
    SESSION_CONTEXT('MY_VAR'),
    NEWUID()
FROM t;

-- Window functions
SELECT
    ROW_NUMBER() OVER (PARTITION BY a ORDER BY b DESC),
    SUM(a) OVER (ORDER BY b ROWS BETWEEN 1 PRECEDING AND CURRENT ROW),
    SUM(a) OVER (PARTITION BY c ORDER BY b ROWS UNBOUNDED PRECEDING),
    MEDIAN(a) OVER (ORDER BY b GROUPS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW),
    LAG(a, 1, 0) OVER (PARTITION BY c ORDER BY b),
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY a) OVER (PARTITION BY c),
    BINNING(VALUE => a, BIN_COUNT => 4) OVER ()
FROM t;

SELECT PERCENTILE_DISC(0.5) WITHIN GROUP (ORDER BY a DESC NULLS LAST) FROM t;

-- Functions with regular expressions
SELECT
    REPLACE_REGEXPR('[0-9]+' IN a WITH '#'),
    REPLACE_REGEXPR('(\d)' FLAG 'i' IN UPPER(a) WITH '\1' FROM 2 OCCURRENCE ALL),
    REPLACE_REGEXPR('x' || b IN a || 'y' WITH '' OCCURRENCE 1),
    SUBSTR_REGEXPR('[a-z]+' IN a),
    SUBSTRING_REGEXPR('([a-z])([0-9])' FLAG 'ms' IN a FROM 1 OCCURRENCE 2 GROUP 1),
    LOCATE_REGEXPR(START 'x' IN a),
    LOCATE_REGEXPR(AFTER 'x' FLAG 'i' IN a GROUP 1),
    OCCURRENCES_REGEXPR('x' IN TO_NVARCHAR(a))
FROM t;

-- Full-text search
SELECT SCORE() AS s, a FROM t WHERE CONTAINS(a, 'cap', FUZZY(0.8));

SELECT a FROM t WHERE CONTAINS(*, 'cap');

SELECT a FROM t WHERE CONTAINS((a, b), 'cap', FUZZY(0.8, 'similarCalculationMode=search')) AND c = 1;

-- One of the results of a function
SELECT my_function(a, b).total AS total, my_schema.my_function(a).x + 1 FROM t;

SELECT DFT(a, 8 ORDER BY b).REAL FROM t;
