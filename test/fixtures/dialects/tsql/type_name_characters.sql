-- A user-defined type name has the same characters as any other name
-- (ScriptDOM's Identifier token): a leading underscore, and @, $ and # after
-- the first character.
DECLARE @a _mytype(10);
DECLARE @b dbo.t$x;
CREATE TABLE t (a _mytype, b dbo.t#1 NOT NULL);
SELECT CAST(a AS _t), TRY_CAST(a AS t@2), CONVERT(_t, a);
