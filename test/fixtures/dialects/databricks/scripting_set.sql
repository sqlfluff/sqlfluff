CREATE PROCEDURE greet(first_name STRING, last_name STRING)
LANGUAGE SQL
AS BEGIN
    DECLARE full_name STRING;
    DECLARE is_short, is_long BOOLEAN;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION SET full_name = 'n' || 'a';

    SET full_name = first_name || ' ' || last_name;
    SET is_short = length(full_name) <= 10;
    SET is_short = DEFAULT, is_long = full_name <> 'x';
    SET full_name = (SELECT max(name) FROM people);
    SET (full_name, last_name) = (SELECT max(name), min(name) FROM people);

    -- Still a config property
    SET spark.sql.shuffle.partitions = 10;
    SET spark.sql.session.timeZone = America/New_York;
    SET spark.sql.sources.partitionOverwriteMode = dynamic,static;
END;
