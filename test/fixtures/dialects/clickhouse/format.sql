SELECT test FROM toto FORMAT CSV;

SELECT 1 FORMAT CSV;

SELECT 1 as test FORMAT CSV;

SELECT test FROM dual where test = '1' FORMAT CSV;

SELECT test FROM dual where test = '1' FORMAT CSV SETTINGS format_csv_delimiter = ',';

-- The server looks format names up after parsing, case-insensitively, so any
-- name parses: an alias, any case, a quoted name, or one newer than our tests.
SELECT 1 FORMAT TSV;

SELECT 1 FORMAT jsoneachrow;

SELECT 1 FORMAT `JSONEachRow`;

SELECT 1 FORMAT "JSONEachRow";

SELECT 1 FORMAT Null;

SELECT 1 FORMAT JSONLines SETTINGS output_format_json_quote_64bit_integers = 0;
