SHOW GRANTS ON DATABASE demo_db;

SHOW GRANTS ON SCHEMA demo_db.demo_schema FOR alice;

SHOW GRANTS ON TABLE demo_schema.t FOR ROLE sales LIMIT 10;

SHOW GRANTS ON demo_db.demo_schema.t FOR PUBLIC;

SHOW GRANTS ON t;

SHOW GRANTS ON FUNCTION demo_schema.f(int, varchar);

SHOW GRANTS ON FUNCTION demo_db.demo_schema.f;

SHOW GRANTS ON TEMPLATE demo_db.demo_schema.my_template;

SHOW GRANTS FOR alice;

SHOW GRANTS FOR ROLE sales FROM DATABASE demo_db LIMIT 100;
