-- AlterTableColumnClausesSegment
ALTER TABLE table_name RENAME COLUMN old_column_name TO new_column_name;

-- add_column_clause
ALTER TABLE table_name
ADD (column_name NUMBER(18));

-- modify_column_clauses
ALTER TABLE table_name
MODIFY column_name NUMBER(18);

-- drop_column_clause
ALTER TABLE table_name
DROP COLUMN column_name;

ALTER TABLE table_name
DROP (column_name_one, column_name_two);

-- AlterTableConstraintClauses
ALTER TABLE table_name
ADD CONSTRAINT constraint_name
FOREIGN KEY (column_name) REFERENCES other_table_name (other_column_name);

-- add_constraint_clause with bracketed constraints
ALTER TABLE table_name ADD (
    CONSTRAINT constraint_name
    FOREIGN KEY (column_name) REFERENCES other_table_name (other_column_name));

ALTER TABLE table_name ADD (
    CONSTRAINT pk_name PRIMARY KEY (column_name),
    CONSTRAINT fk_name FOREIGN KEY (column_name) REFERENCES other_table_name (other_column_name));

-- rename_constraint_clause
ALTER TABLE table_name RENAME CONSTRAINT source_constraint_name TO target_constraint_name;

-- drop_constraint_clause
ALTER TABLE table_name DROP CONSTRAINT constraint_name;

ALTER TABLE table_name
MODIFY (column_name NOT NULL ENABLE);

ALTER TABLE table_name MODIFY
(column_name DEFAULT 10);

ALTER TABLE table_name
MODIFY (column_name DEFAULT 10 NOT NULL ENABLE);

ALTER TABLE employees ADD CONSTRAINT salary_check CHECK (salary > 0);

-- add_column_clause with an inline column-level PRIMARY KEY ... USING INDEX
ALTER TABLE table_name
ADD (column_name NUMBER CONSTRAINT pk_column_name PRIMARY KEY USING INDEX TABLESPACE idx_ts);

-- modify_column_clause with an inline column-level UNIQUE ... USING INDEX
ALTER TABLE table_name
MODIFY (column_name VARCHAR2(10) CONSTRAINT uq_column_name UNIQUE USING INDEX PCTFREE 10);

-- Move a table into a new segment, optionally in another tablespace.
ALTER TABLE report MOVE;
ALTER TABLE report MOVE ONLINE;

ALTER TABLE REPORT
MOVE TABLESPACE ILO_DATA_01;

ALTER TABLE app.report MOVE ONLINE TABLESPACE archive_ts
    COMPRESS PARALLEL 2;

ALTER TABLE report MOVE TABLESPACE "New Space" STORAGE (INITIAL 64K);

ALTER TABLE report MOVE ONLINE TABLESPACE users UPDATE INDEXES;

ALTER TABLE report MOVE INCLUDING ROWS WHERE id > 10 AND status = 'OPEN'
    ONLINE TABLESPACE users ALLOW CLUSTERING
    UPDATE INDEXES (report_ix TABLESPACE idx_ts, report_pk TABLESPACE pk_ts);

ALTER TABLE report MOVE TABLESPACE users
    LOB (doc) STORE AS (TABLESPACE docs)
    LOB (photo) STORE AS SECUREFILE photo_seg (TABLESPACE photos ENABLE STORAGE IN ROW)
    PARALLEL 2 DISALLOW CLUSTERING;

ALTER TABLE report MOVE LOB (notes, details)
    STORE AS BASICFILE (TABLESPACE docs DISABLE STORAGE IN ROW CHUNK 8192);

ALTER TABLE report MOVE LOB (notes)
    STORE AS BASICFILE (TABLESPACE docs PCTVERSION 10 FREEPOOLS 2);

-- Partition and subpartition moves
ALTER TABLE report MOVE PARTITION p1 TABLESPACE users UPDATE GLOBAL INDEXES ONLINE;
ALTER TABLE report MOVE SUBPARTITION sp1 TABLESPACE archive_ts UPDATE INDEXES;
ALTER TABLE report MOVE PARTITION FOR (42) TABLESPACE users;

-- Local index storage when moving a table partition or subpartition.
ALTER TABLE report MOVE PARTITION p1 TABLESPACE users
    UPDATE INDEXES (report_ix (PARTITION p1 TABLESPACE idx_ts),
                    report_ix2 (PARTITION));

ALTER TABLE report MOVE PARTITION p1
    UPDATE INDEXES (report_ix (PARTITION p1
        (SUBPARTITION sp1 TABLESPACE idx_ts,
         SUBPARTITION sp2 TABLESPACE archive_ts)));

ALTER TABLE report MOVE SUBPARTITION sp1
    UPDATE INDEXES (report_ix (SUBPARTITION sp1 TABLESPACE idx_ts));

-- Table and partition options precede LOB storage.
ALTER TABLE report MOVE TABLESPACE archive_ts LOB (notes) STORE AS SECUREFILE;
ALTER TABLE report MOVE STORAGE (INITIAL 64K) LOB (notes) STORE AS SECUREFILE;
ALTER TABLE report MOVE PARTITION p1 INDEXING OFF LOB (notes) STORE AS SECUREFILE;
ALTER TABLE report MOVE PARTITION p1 INDEXING ON LOB (notes) STORE AS SECUREFILE;
ALTER TABLE report MOVE PARTITION p1 READ ONLY LOB (notes) STORE AS SECUREFILE;
ALTER TABLE report MOVE PARTITION p1 READ WRITE LOB (notes) STORE AS SECUREFILE;

-- A partition filter follows the unnamed LOB storage clause.
ALTER TABLE report MOVE PARTITION p1 LOB (notes) STORE AS SECUREFILE
    INCLUDING ROWS WHERE id > 10;

-- Unreserved words can name a LOB segment or start the next clause.
ALTER TABLE report MOVE LOB (doc) STORE AS SECUREFILE allow ALLOW CLUSTERING;
ALTER TABLE report MOVE LOB (doc) STORE AS SECUREFILE disallow DISALLOW CLUSTERING;
ALTER TABLE report MOVE PARTITION p1 LOB (doc) STORE AS SECUREFILE invalidate
    INVALIDATE GLOBAL INDEXES;
ALTER TABLE report MOVE LOB (doc) STORE AS SECUREFILE lob (TABLESPACE docs)
    LOB (notes) STORE AS SECUREFILE varray;

ALTER TABLE report MOVE LOB (doc) STORE AS SECUREFILE ALLOW CLUSTERING;
ALTER TABLE report MOVE LOB (doc) STORE AS SECUREFILE DISALLOW CLUSTERING;
ALTER TABLE report MOVE PARTITION p1 LOB (doc) STORE AS SECUREFILE
    INVALIDATE GLOBAL INDEXES;

-- LOB retention, caching, compression, deduplication and encryption options.
ALTER TABLE report MOVE LOB (doc)
    STORE AS SECUREFILE (NOCACHE FILESYSTEM_LIKE_LOGGING);

ALTER TABLE report MOVE LOB (notes)
    STORE AS BASICFILE (RETENTION CACHE READS LOGGING);

ALTER TABLE report MOVE LOB (doc)
    STORE AS SECUREFILE
    (RETENTION MIN 60 CACHE READS NOLOGGING COMPRESS HIGH DEDUPLICATE ENCRYPT USING 'AES256');

ALTER TABLE report MOVE LOB (doc)
    STORE AS SECUREFILE (RETENTION AUTO COMPRESS MEDIUM KEEP_DUPLICATES DECRYPT);

ALTER TABLE report MOVE LOB (doc)
    STORE AS SECUREFILE (RETENTION NONE COMPRESS LOW ENCRYPT);

ALTER TABLE report MOVE LOB (doc)
    STORE AS SECUREFILE (RETENTION MAX STORAGE (MAXSIZE 100M) NOCOMPRESS ENCRYPT USING 'AES256' IDENTIFIED BY example_password);

-- Partition move options and a local domain index parameter string.
ALTER TABLE report MOVE PARTITION p1 TABLESPACE users INVALIDATE GLOBAL INDEXES;
ALTER TABLE report MOVE PARTITION p1 MAPPING TABLE TABLESPACE users;
ALTER TABLE report MOVE SUBPARTITION sp1 INDEXING OFF TABLESPACE archive_ts;
ALTER TABLE report MOVE PARTITION p1
    UPDATE INDEXES (report_domain_ix (PARTITION p1 PARAMETERS ('x')));

ALTER TABLE report MOVE PARTITION p1
    UPDATE INDEXES (report_ix (PARTITION p1 USABLE));

ALTER TABLE report MOVE PARTITION p1
    UPDATE INDEXES (report_ix (PARTITION p1
        (SUBPARTITION sp1 UNUSABLE, SUBPARTITION USABLE)));

ALTER TABLE report MOVE PARTITION p1
    UPDATE INDEXES (report_ix (PARTITION p1 STORE IN (idx_ts, archive_ts)));

-- Index-organized table storage.
ALTER TABLE report_iot MOVE TABLESPACE users NOMAPPING COMPRESS 2
    PCTTHRESHOLD 25 INCLUDING payload OVERFLOW TABLESPACE overflow_ts;

-- VARRAY LOB storage.
ALTER TABLE report MOVE TABLESPACE users
    VARRAY coordinates STORE AS SECUREFILE LOB coord_lob (TABLESPACE varray_ts)
    LOB (notes) STORE AS (TABLESPACE docs);

ALTER TABLE report MOVE VARRAY coordinates NOT SUBSTITUTABLE AT ALL LEVELS
    STORE AS SECUREFILE LOB (TABLESPACE varray_ts);

ALTER TABLE report MOVE VARRAY coordinates NOT SUBSTITUTABLE AT ALL LEVELS;

ALTER TABLE report MOVE VARRAY coordinates ELEMENT IS OF TYPE (ONLY geometry.coordinate_t)
    STORE AS SECUREFILE LOB (TABLESPACE varray_ts);

-- Oracle 21c native JSON storage.
ALTER TABLE report MOVE TABLESPACE users JSON (payload) STORE AS (TABLESPACE json_ts);

-- Partition storage and access mode.
ALTER TABLE report MOVE PARTITION p1 READ ONLY TABLESPACE archive_ts;
ALTER TABLE report MOVE PARTITION p1 READ WRITE TABLESPACE users
    NESTED TABLE entries STORE AS entries_store (TABLESPACE nested_ts);

ALTER TABLE report MOVE PARTITION p1
    NESTED TABLE entries STORE AS entries_store RETURN AS LOCATOR;

ALTER TABLE report MOVE PARTITION p1
    NESTED TABLE entries STORE AS entries_store
    (TABLESPACE nested_ts LOB (doc) STORE AS (TABLESPACE docs)) RETURN VALUE;

ALTER TABLE report MOVE PARTITION p1
    LOB (doc) STORE AS SECUREFILE
    NESTED TABLE entries STORE AS entries_store
    (NESTED TABLE details STORE AS details_store (TABLESPACE nested_ts));

-- Anonymous inner collections and storage table object properties.
ALTER TABLE report MOVE PARTITION p1
    NESTED TABLE entries STORE AS entries_store
    (NESTED TABLE COLUMN_VALUE STORE AS details_store (TABLESPACE nested_ts));

ALTER TABLE report MOVE PARTITION p1
    NESTED TABLE entries STORE AS entries_store
    (VARRAY COLUMN_VALUE STORE AS LOB detail_lob (TABLESPACE varray_ts));

ALTER TABLE report MOVE PARTITION p1
    NESTED TABLE entries STORE AS entries_store
    ((PRIMARY KEY (nested_table_id, entry_id)) TABLESPACE nested_ts);

ALTER TABLE report MOVE PARTITION p1
    NESTED TABLE entries STORE AS entries_store
    ((CONSTRAINT entries_pk PRIMARY KEY (nested_table_id, entry_id))
        ORGANIZATION INDEX TABLESPACE nested_ts) RETURN AS LOCATOR;

ALTER TABLE report MOVE PARTITION p1
    NESTED TABLE entries STORE AS entries_store
    ((PRIMARY KEY (nested_table_id, entry_id))
        ORGANIZATION INDEX TABLESPACE nested_ts
        PCTTHRESHOLD 25 INCLUDING payload OVERFLOW TABLESPACE overflow_ts);

ALTER TABLE report MOVE PARTITION p1
    NESTED TABLE entries STORE AS entries_store
    ((entry_id DEFAULT (1 + 2) NOT NULL, UNIQUE (entry_id)) TABLESPACE nested_ts);

-- Internal and external partitions of a hybrid partitioned table.
ALTER TABLE report MOVE PARTITION p1 INTERNAL TABLESPACE users;
ALTER TABLE report MOVE PARTITION p1 EXTERNAL TABLESPACE users;
ALTER TABLE report MOVE PARTITION FOR (10) INTERNAL READ ONLY TABLESPACE users;
