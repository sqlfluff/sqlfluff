-- https://www.postgresql.org/docs/current/functions-xml.html#FUNCTIONS-XML-PROCESSING-XMLTABLE

-- Every kind of column, joined to the table that holds the document
SELECT xmltable.*
FROM xmldata,
    XMLTABLE(
        '//ROWS/ROW'
        PASSING data
        COLUMNS
            id int PATH '@id',
            ordinality FOR ORDINALITY,
            "COUNTRY_NAME" text,
            country_id text PATH 'COUNTRY_ID' NOT NULL,
            size_sq_km float PATH 'SIZE[@unit = "sq_km"]',
            size_other text PATH 'concat(SIZE[@unit!="sq_km"], " ", SIZE[@unit!="sq_km"]/@unit)',
            premier_name text PATH 'PREMIER_NAME' DEFAULT 'not specified'
    );

-- Namespaces and an alias
SELECT x.*
FROM XMLTABLE(
    XMLNAMESPACES('http://example.com/myns' AS x, 'http://example.com/b' AS "B"),
    '/x:example/x:item'
    PASSING (SELECT data FROM xmldata)
    COLUMNS
        foo int PATH '@foo',
        bar int PATH '@B:bar'
) AS x;

-- The passing mechanism is accepted before and after the document
SELECT x.id FROM xmltable('/r' PASSING BY REF ('<r/>'::xml) COLUMNS id int NULL) AS x;

SELECT x.id
FROM t, xmltable('/r' PASSING BY VALUE t.doc BY REF COLUMNS id int) AS x (id);

-- LATERAL
SELECT t.id, x.name
FROM t
LEFT JOIN LATERAL XMLTABLE(
    ('/' || t.root) PASSING t.doc COLUMNS name text DEFAULT upper(t.fallback) PATH 'n'
) AS x ON TRUE;
