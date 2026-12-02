CREATE SCHEMA asdf;

CREATE SCHEMA IF NOT EXISTS asdf;

CREATE SCHEMA asdf AUTHORIZATION bob;

CREATE SCHEMA AUTHORIZATION bob;

CREATE SCHEMA IF NOT EXISTS asdf AUTHORIZATION bob;

CREATE SCHEMA IF NOT EXISTS AUTHORIZATION bob;

-- The schema elements share the final semicolon of the CREATE SCHEMA statement.
CREATE SCHEMA staging AUTHORIZATION bob
    CREATE TABLE test (id INT, "grant" INT)
    CREATE SEQUENCE test_seq
    CREATE INDEX test_idx ON test (id)
    CREATE TRIGGER test_trg AFTER INSERT ON test
        FOR EACH ROW EXECUTE FUNCTION log_insert()
    CREATE VIEW test_view AS SELECT test.grant FROM test
    GRANT SELECT ON test TO reader;
