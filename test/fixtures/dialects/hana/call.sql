CALL my_procedure();

CALL my_schema.my_procedure(1, 'x', ?);

CALL "my_schema"."my.package::my_procedure"(:p1, -5, a + 1) WITH OVERVIEW;

CALL my_procedure(in_var => 1, out_var => ?) IN DEBUG MODE;

CALL my_schema.my_procedure;

CALL my_procedure(1) WITH HINT (ROUTE_TO(1));
