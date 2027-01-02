-- https://docs.aws.amazon.com/redshift/latest/dg/materialized-view-refresh-sql-command.html
REFRESH MATERIALIZED VIEW tickets_mv;

REFRESH MATERIALIZED VIEW my_schema.tickets_mv;

REFRESH MATERIALIZED VIEW tickets_mv RESTRICT;

REFRESH MATERIALIZED VIEW my_schema.tickets_mv CASCADE;
