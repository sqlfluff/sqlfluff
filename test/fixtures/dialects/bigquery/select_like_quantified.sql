SELECT name FROM products WHERE name LIKE ANY ('%pizza%', '%pasta%');

SELECT name FROM products WHERE name LIKE SOME ('%pizza%', '%pasta%');

SELECT name FROM products WHERE name NOT LIKE ALL ('%pizza%', '%pasta%');

SELECT name FROM products WHERE name LIKE ANY UNNEST(['%pizza%', '%pasta%']);
