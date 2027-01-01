SELECT 17 MEMBER OF('[23, "abc", 17, "ab", 10]');

SELECT 'ab' MEMBER OF ('[23, "abc", 17, "ab", 10]');

SELECT id FROM t WHERE 3 MEMBER OF (t.tags);

SELECT id FROM t WHERE JSON_ARRAY(4, 5) MEMBER OF (JSON_ARRAY(1, 2, JSON_ARRAY(4, 5)));

SELECT id FROM t WHERE NOT (3 MEMBER OF (t.tags)) AND id > 1;

SELECT CAST('[4,5]' AS JSON) MEMBER OF('[[3,4],[4,5]]');

SELECT member, t.member FROM t;

SELECT a AS member FROM t WHERE member MEMBER OF (t.tags);
