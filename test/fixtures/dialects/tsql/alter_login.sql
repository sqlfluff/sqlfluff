-- https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-login-transact-sql
ALTER LOGIN Mary5 ENABLE;

ALTER LOGIN [Mary5] DISABLE;

ALTER LOGIN Mary5 WITH PASSWORD = '<enterStrongPasswordHere>';

ALTER LOGIN Mary5 WITH PASSWORD = '<enterStrongPasswordHere>'
    OLD_PASSWORD = '<oldWeakPasswordHere>';

ALTER LOGIN [Mary5] WITH PASSWORD = '****' UNLOCK;

ALTER LOGIN [Mary5] WITH PASSWORD = N'****' MUST_CHANGE,
    CHECK_EXPIRATION = ON, CHECK_POLICY = ON;

ALTER LOGIN TestUser WITH
    PASSWORD = 0x01000CF35567C60BFB41EBDE4CF700A985A13D773D6B45B90900 HASHED;

ALTER LOGIN Mary5 WITH NAME = John2;

ALTER LOGIN [Mary5] WITH DEFAULT_DATABASE = master, DEFAULT_LANGUAGE = us_english;

ALTER LOGIN John2 WITH CREDENTIAL = Custodian04;

ALTER LOGIN John2 WITH NO CREDENTIAL;

ALTER LOGIN Mary5 ADD CREDENTIAL EKMProvider1;

ALTER LOGIN Mary5 DROP CREDENTIAL EKMProvider1;

-- The new keywords can still be used as identifiers
SELECT hashed, unlock FROM dbo.login_events;
