-- Oracle 19c IS JSON: combinations of NOT, FORMAT JSON, STRICT/LAX and UNIQUE KEYS.
SELECT payload FROM json_documents WHERE payload IS JSON;
SELECT payload FROM json_documents WHERE payload IS JSON WITH UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS JSON WITHOUT UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS JSON STRICT;
SELECT payload FROM json_documents WHERE payload IS JSON STRICT WITH UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS JSON STRICT WITHOUT UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS JSON LAX;
SELECT payload FROM json_documents WHERE payload IS JSON LAX WITH UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS JSON LAX WITHOUT UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS JSON FORMAT JSON;
SELECT payload FROM json_documents WHERE payload IS JSON FORMAT JSON WITH UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS JSON FORMAT JSON WITHOUT UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS JSON FORMAT JSON STRICT;
SELECT payload FROM json_documents WHERE payload IS JSON FORMAT JSON STRICT WITH UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS JSON FORMAT JSON STRICT WITHOUT UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS JSON FORMAT JSON LAX;
SELECT payload FROM json_documents WHERE payload IS JSON FORMAT JSON LAX WITH UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS JSON FORMAT JSON LAX WITHOUT UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS NOT JSON;
SELECT payload FROM json_documents WHERE payload IS NOT JSON WITH UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS NOT JSON WITHOUT UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS NOT JSON STRICT;
SELECT payload FROM json_documents WHERE payload IS NOT JSON STRICT WITH UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS NOT JSON STRICT WITHOUT UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS NOT JSON LAX;
SELECT payload FROM json_documents WHERE payload IS NOT JSON LAX WITH UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS NOT JSON LAX WITHOUT UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS NOT JSON FORMAT JSON;
SELECT payload FROM json_documents WHERE payload IS NOT JSON FORMAT JSON WITH UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS NOT JSON FORMAT JSON WITHOUT UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS NOT JSON FORMAT JSON STRICT;
SELECT payload FROM json_documents WHERE payload IS NOT JSON FORMAT JSON STRICT WITH UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS NOT JSON FORMAT JSON STRICT WITHOUT UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS NOT JSON FORMAT JSON LAX;
SELECT payload FROM json_documents WHERE payload IS NOT JSON FORMAT JSON LAX WITH UNIQUE KEYS;
SELECT payload FROM json_documents WHERE payload IS NOT JSON FORMAT JSON LAX WITHOUT UNIQUE KEYS;

-- Inline and table constraints, including a BLOB with FORMAT JSON.
CREATE TABLE json_documents (
    payload CLOB CHECK (payload IS JSON),
    binary_payload BLOB CHECK (binary_payload IS JSON FORMAT JSON STRICT WITH UNIQUE KEYS),
    CONSTRAINT valid_payload CHECK (payload IS JSON)
);

-- Predicate boundaries and nesting.
SELECT CASE WHEN payload IS JSON THEN 1 ELSE 0 END AS valid_json
FROM json_documents
WHERE (payload IS JSON AND payload IS NOT NULL)
    OR NOT (payload IS NOT JSON LAX WITHOUT UNIQUE KEYS);

-- Original reported statement.
CREATE TABLE EJH_ENTITY_JSON_HISTORY
(
  EJH_ID          NUMBER(18, 0)     DEFAULT EJH_ID_SEQ.NEXTVAL NOT NULL,
  EJH_ENTITY_TYPE VARCHAR2(32 CHAR) NOT NULL,
  EJH_ROW_ID      NUMBER(18, 0)     NOT NULL,
  EJH_DDC_ID      NUMBER(18, 0)     NOT NULL,
  EJH_OPERATION   VARCHAR2(10 CHAR) NOT NULL,
  EJH_VERSION     NUMBER(19, 0),
  EJH_PAYLOAD     CLOB,
  EJH_CHANGED     TIMESTAMP(6)      DEFAULT SYSTIMESTAMP        NOT NULL,
  EJH_CHANGED_BY  VARCHAR2(64 CHAR),
  CONSTRAINT PK_EJH_ENTITY_JSON_HISTORY PRIMARY KEY (EJH_ID),
  CONSTRAINT CHK_EJH_OPERATION CHECK (EJH_OPERATION IN ('INSERT', 'UPDATE', 'DELETE')),
  CONSTRAINT CHK_EJH_PAYLOAD_JSON CHECK (EJH_PAYLOAD IS JSON),
  CONSTRAINT FK_EJH_DDC_ID FOREIGN KEY (EJH_DDC_ID)
    REFERENCES DDC_DUE_DILIGENCE_CASE (DDC_ID)
    ON DELETE CASCADE
);

-- Oracle 21c IS JSON: scalar handling alone and with other modifiers.
SELECT payload FROM json_documents WHERE payload IS JSON ALLOW SCALARS;
SELECT payload FROM json_documents WHERE payload IS JSON LAX ALLOW SCALARS;
SELECT payload FROM json_documents WHERE payload IS JSON (STRICT) DISALLOW SCALARS WITH UNIQUE KEYS;

SELECT binary_payload
FROM json_documents
WHERE binary_payload IS NOT JSON FORMAT JSON (LAX) DISALLOW SCALARS WITHOUT UNIQUE KEYS;

-- Oracle 26ai SQL Language Reference: schema validation with IS JSON.
CREATE TABLE validated_documents (
    payload JSON CHECK (payload IS JSON VALIDATE USING '{"type":"object"}')
);

SELECT payload FROM json_documents WHERE payload IS JSON VALIDATE '{}';
SELECT payload FROM json_documents WHERE payload IS NOT JSON VALIDATE CAST USING '{}';
SELECT payload FROM json_documents WHERE payload IS JSON VALIDATE CAST app.payload_domain;
