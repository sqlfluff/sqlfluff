GRANT SELECT ON db*.* TO john;

GRANT SELECT ON db.my_tables* TO john;

GRANT SELECT ON my_tables* TO john;

GRANT INSERT, SELECT ON db.events* TO john, mary WITH GRANT OPTION;

REVOKE SELECT ON db*.* FROM john;

REVOKE SELECT ON db.my_tables* FROM john;

CHECK GRANT SELECT ON db*.*;

CHECK GRANT SELECT ON db.my_tables*;

-- As with db.*, a space may come before the dot.
GRANT SELECT ON db* .* TO john;

GRANT SELECT ON db .my_tables* TO john;
