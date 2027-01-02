CREATE TABLE foodb.events ON CLUSTER '{cluster}' (
        timestamp DateTime,
        mt_id UInt32,
        event VARCHAR,
        uuid UUID,
        value Int32
)
ENGINE = ReplicatedMergeTree('/clickhouse/{cluster}/databases/{database}/all/tables/{table}', '{replica}')
ORDER BY (mt_id, toStartOfDay(timestamp), event, uuid)
SETTINGS index_granularity = 8192;

CREATE TABLE t (a UInt32) ENGINE = MergeTree ORDER BY tuple();

CREATE TABLE t (d DateTime) ENGINE = MergeTree ORDER BY toDate(d);

CREATE TABLE t (a UInt32, d Date) ENGINE = MergeTree
ORDER BY intHash32(a) % 8
PARTITION BY d
SETTINGS index_granularity = 8192;

CREATE TABLE t (a UInt32, b UInt32) ENGINE = MergeTree ORDER BY (a + b) % 8;

CREATE TABLE t (a UInt32) ENGINE = MergeTree ORDER BY (a DESC);

CREATE TABLE t (a UInt32, b UInt32) ENGINE = MergeTree ORDER BY (a DESC, b);

CREATE TABLE t (a UInt32, b UInt32) ENGINE = MergeTree ORDER BY (a ASC, b);
