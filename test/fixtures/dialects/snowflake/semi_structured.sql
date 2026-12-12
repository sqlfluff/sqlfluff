-- tests parsing of table functions and semi structured accessing.
SELECT
    ticket_id,
    value:value AS uncasted,
    value:id::bigint AS field_id,
    value:value::STRING AS field_val,
    value:thing[4].foo AS another_val,
    value:thing[4].bar.baz[0].foo::bigint AS another_val,
    array_field[0].array_element_property as test_array_access
FROM raw_tickets, lateral flatten(INPUT => custom_fields);

SELECT
    value:point:from:latitude::NUMBER(10, 6) AS lat,
    value:point:from:longitude::NUMBER(10, 6) AS lng
FROM table1;

SELECT VALUE
FROM T, LATERAL FLATTEN(input => T.ARR, outer => TRUE, "quoted_arg" => 1);

SELECT 1
FROM TABLE(GENERATOR(rowcount => 10));
