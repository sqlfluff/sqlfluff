-- MERGE with ONLY, which leaves out tables that inherit from the named table

MERGE INTO ONLY customers
USING updates
ON customers.id = updates.id
WHEN MATCHED THEN
    UPDATE SET email = updates.email;

MERGE INTO ONLY customers AS c
USING updates AS u
ON c.id = u.id
WHEN MATCHED THEN
    DELETE
WHEN NOT MATCHED THEN
    INSERT (id, email) VALUES (u.id, u.email);

MERGE INTO customers
USING ONLY updates AS u
ON customers.id = u.id
WHEN MATCHED THEN
    DELETE;
