-- A function name has the same characters as any other name (ScriptDOM's
-- Identifier token): a leading underscore, and @, $ and # after the first
-- character.
SELECT dbo._f(1), dbo.f$x(1), dbo.f#1(1), dbo.f@2(1), _g(1);
SELECT * FROM dbo._tvf(1);
SELECT a FROM t WHERE _f(a) = 1;
