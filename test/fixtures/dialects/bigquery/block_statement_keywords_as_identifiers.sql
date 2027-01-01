-- https://cloud.google.com/bigquery/docs/reference/standard-sql/procedural-language
-- Some keywords which end a block are valid identifiers in the statements within it
BEGIN
  INSERT INTO mydataset.mylog (message, exception)
  SELECT message, exception FROM mydataset.mytable;
  SELECT MAX(t.exception) AS exception FROM mydataset.mytable AS t;
EXCEPTION WHEN ERROR THEN
  SELECT exception FROM mydataset.mytable;
END;

CREATE OR REPLACE PROCEDURE mydataset.myprocedure()
BEGIN
  SELECT exception FROM mydataset.mytable;
END;

IF x > 10 THEN
  SELECT elseif FROM mydataset.mytable;
END IF;

REPEAT
  SELECT until FROM mydataset.mytable;
UNTIL TRUE
END REPEAT;

LOOP
  SELECT CASE WHEN a THEN 1 ELSE 2 END loop FROM mydataset.mytable;
  LEAVE;
END LOOP;

WHILE x > 10 DO
  SELECT CASE WHEN a THEN 1 ELSE 2 END while FROM mydataset.mytable;
END WHILE;

-- CASE expression with ELSE in a FOR block
FOR record IN (SELECT a FROM mydataset.mytable) DO
  SELECT CASE WHEN record.a THEN 1 ELSE 2 END;
END FOR;
