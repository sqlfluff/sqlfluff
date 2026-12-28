SELECT 'hello'.upper().lower();

SELECT ('hello' || ' world').upper();

SELECT [1, 2, 3].list_sum();

SELECT tbl.name.trim().replace('a', 'b') AS name FROM tbl;

SELECT 'a b'.string_split(' ').list_aggr('string_agg', '|').concat('.');

SELECT names[1].trim()[1:2].upper() FROM tbl;

SELECT [1, 2].list_transform(lambda x: x + 1).list_sum();

SELECT upper(name).lower()::VARCHAR FROM tbl WHERE name.trim().length() > 1;
