REVOKE lc_anonymous FROM lc_api;
REVOKE MAINTAIN ON TABLE my_table FROM my_user;
REVOKE ALTER SYSTEM ON PARAMETER work_mem FROM my_user CASCADE;

-- Role specifications other than a role name.
-- https://www.postgresql.org/docs/current/sql-revoke.html
REVOKE role_a FROM SESSION_USER;
REVOKE role_a FROM CURRENT_ROLE CASCADE;
REVOKE SELECT ON my_table FROM my_user, SESSION_USER;
REVOKE GRANT OPTION FOR SELECT ON my_table FROM CURRENT_USER;
