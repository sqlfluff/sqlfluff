update dbo.Cases
set [Flg] = 1
where ID in (select distinct [ID] from dbo.CX)
OPTION (Label = 'Cases') ;

update
	tt
set
	tt.rn += 1
from
	table1 as tt
join
	src
	on tt._id = src._id;

UPDATE stuff SET
  deleted = 1
OUTPUT DELETED.* INTO trash
WHERE useless = 1;

UPDATE dbo.SomeTable SET SomeColumn='Update' WHERE CURRENT OF db_cursor;

UPDATE TOP (10) PERCENT SomeTable SET SomeColumn='Updated';

-- Setting variables, alone or together with a column
UPDATE dbo.SomeTable SET @NewValue = SomeColumn = NULL;

UPDATE dbo.SomeTable
SET
    @NewValue = Counter = Counter + 1,
    OtherColumn = 2
WHERE ID = 1;

UPDATE dbo.SomeTable SET @NewValue = Counter += 1;

UPDATE dbo.SomeTable SET @OldValue = Counter, Counter = NULL;
