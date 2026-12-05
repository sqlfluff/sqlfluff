-- A bracketed identifier can hold any character. A right bracket in it is
-- written twice, and a left bracket needs no escape.
-- https://learn.microsoft.com/en-us/sql/t-sql/functions/quotename-transact-sql

-- QUOTENAME('abc[]def') returns [abc[]]def]
SELECT [abc[]]def] FROM dbo.t;

SELECT [a]]b] AS [x]]y]
FROM [dbo].[t]]1];

SELECT 1 AS []]];

CREATE TABLE [dbo].[tbl]]x] ([col]]1] INT, [col[2] INT);

EXEC [dbo].[sp]]run];

-- A name like the ones in the First Responder Kit tests
IF NOT EXISTS (SELECT 1 FROM [##FRK'雪]]sp_BlitzCache])
    THROW 51000, 'Missing table', 1;
