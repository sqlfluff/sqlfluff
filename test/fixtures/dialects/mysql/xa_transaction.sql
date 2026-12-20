XA START 'xatest';

XA BEGIN 'global', 'branch';

XA START 'global', 'branch', 42 JOIN;

XA START 'global' RESUME;

XA END 'global';

XA END 'global' SUSPEND;

XA END 'global' SUSPEND FOR MIGRATE;

XA PREPARE 'global', 'branch', 42;

XA COMMIT 'global';

XA COMMIT 'global' ONE PHASE;

XA ROLLBACK 'global';

XA RECOVER;

XA RECOVER CONVERT XID;

XA START X'6162', 0x6364, 1;

XA START 0x6162, X'6364', 1;

XA END b'01100001', B'01100010';

SELECT id FROM employees;
