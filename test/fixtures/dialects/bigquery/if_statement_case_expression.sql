-- https://cloud.google.com/bigquery/docs/reference/standard-sql/procedural-language#if
-- CASE expressions with ELSE in each branch of an IF statement
IF x > 10 THEN
  SELECT CASE WHEN a THEN 1 ELSE 2 END AS b FROM mydataset.mytable;
ELSEIF x > 5 THEN
  SELECT 1;
  SELECT CASE a WHEN 1 THEN 'one' ELSE 'other' END;
ELSE
  SELECT CASE WHEN a THEN 1 ELSE 2 END;
  SELECT 2;
END IF;

-- Outside of the select clause
IF x > 10 THEN
  SELECT a
  FROM mydataset.mytable
  WHERE CASE WHEN a THEN b ELSE c END
  GROUP BY CASE WHEN a THEN 1 ELSE 2 END
  ORDER BY CASE WHEN a THEN 1 ELSE 2 END;
END IF;

-- In other statements which contain a query
IF x > 10 THEN
  INSERT INTO mydataset.mytable
  SELECT CASE WHEN a THEN 1 ELSE 2 END AS b FROM mydataset.myothertable;

  CREATE OR REPLACE TEMP TABLE mytemptable AS
  SELECT CASE WHEN a THEN 1 ELSE 2 END AS b FROM mydataset.mytable;
END IF;

-- Nested IF statements
BEGIN
  IF x > 10 THEN
    IF y > 10 THEN
      SELECT CASE WHEN a THEN CASE WHEN b THEN 1 ELSE 2 END ELSE 3 END;
    ELSE
      SELECT CASE WHEN a THEN 1 ELSE 2 END;
    END IF;
  ELSE
    SELECT 1;
  END IF;
END;
