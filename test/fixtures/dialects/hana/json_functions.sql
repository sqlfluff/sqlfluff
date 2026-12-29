SELECT
    JSON_VALUE(doc, '$.id'),
    JSON_VALUE(doc, '$.id' RETURNING INTEGER),
    JSON_VALUE(doc, '$.id' RETURNING NVARCHAR(10) DEFAULT 'none' ON EMPTY NULL ON ERROR),
    JSON_VALUE('{"a": 1}', 'strict $.b' ERROR ON EMPTY) AS b
FROM t;

SELECT
    JSON_QUERY(doc, '$.items'),
    JSON_QUERY(doc, '$.items' WITH WRAPPER),
    JSON_QUERY(doc, '$.items' WITHOUT ARRAY WRAPPER),
    JSON_QUERY(t.doc, '$.items' RETURNING VARCHAR(100) WITH CONDITIONAL ARRAY WRAPPER),
    JSON_QUERY(doc, '$.items' WITH UNCONDITIONAL WRAPPER EMPTY ARRAY ON EMPTY EMPTY OBJECT ON ERROR)
FROM t;

SELECT jt.rn, jt.item
FROM JSON_TABLE(t.doc, '$.items[*]' COLUMNS (rn FOR ORDINALITY, item INT PATH '$.item')) AS jt;

SELECT jt.*
FROM t,
    JSON_TABLE(
        t.doc, '$'
        COLUMNS (
            id BIGINT PATH '$.id' DEFAULT 0 ON EMPTY ERROR ON ERROR,
            raw NVARCHAR(100) FORMAT JSON PATH '$.raw' WITH WRAPPER NULL ON EMPTY,
            utf NVARCHAR(100) FORMAT JSON ENCODING UTF8 PATH '$.utf',
            NESTED PATH '$.items[*]' COLUMNS (item NVARCHAR(10) PATH '$.item')
        )
        ERROR ON ERROR
    ) AS jt
WHERE jt.id > 1;
