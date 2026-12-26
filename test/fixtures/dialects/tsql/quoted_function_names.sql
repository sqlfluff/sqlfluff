-- A function name can be quoted like any other name, bracketed or
-- double-quoted, and a bracketed name can hold any character.
-- https://learn.microsoft.com/en-us/sql/relational-databases/databases/database-identifiers
SELECT
    dbo.MyFunc(1),
    dbo.[MyFunc](1),
    dbo."MyFunc"(1),
    dbo.[My Func](1),
    [dbo].[My-Func](1);
