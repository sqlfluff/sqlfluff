DENY INSERT, SELECT ON orders TO alice;

DENY DELETE ON SCHEMA finance TO bob;

DENY SELECT ON orders TO ROLE PUBLIC;

DENY INSERT ON BRANCH audit IN orders TO alice;

DENY ALL PRIVILEGES ON TABLE hive.sales.orders TO USER alice;

DENY CREATE, UPDATE ON SCHEMA hive.finance TO ROLE analyst;

-- BRANCH is not a reserved word
DENY SELECT ON branch TO alice;

DENY OWNERSHIP ON TABLE orders TO alice;

DENY SELECT, CREATE BRANCH ON orders TO alice;

-- USER is not a reserved word
DENY SELECT ON orders TO user;
