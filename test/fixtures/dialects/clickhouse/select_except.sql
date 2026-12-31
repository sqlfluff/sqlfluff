SELECT * EXCEPT (c1) from t1;
SELECT * EXCEPT (c1, c2) from t1;

-- A string is a regular expression matching column names
SELECT * EXCEPT ('^c') from t1;
