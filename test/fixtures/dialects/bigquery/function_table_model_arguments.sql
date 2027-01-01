-- https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions
SELECT * FROM CHANGES(TABLE mydataset.mytable, NULL, CURRENT_TIMESTAMP());

SELECT a.id
FROM APPENDS(TABLE `my-project`.mydataset.mytable, NULL, NULL) AS a;

WITH device_data AS (
  SELECT
    1 AS device_id,
    TIMESTAMP '2025-01-01 00:00:00' AS time
)
SELECT * FROM GAP_FILL(
  TABLE device_data,
  ts_column => 'time',
  bucket_width => INTERVAL 1 MINUTE
);

-- https://cloud.google.com/bigquery/docs/reference/standard-sql/search_functions#vector_search
SELECT * FROM VECTOR_SEARCH(
  TABLE mydataset.base_table,
  'my_embedding',
  TABLE mydataset.query_table,
  top_k => 2
);

-- https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-predict
SELECT * FROM ML.PREDICT(MODEL mydataset.mymodel, TABLE mydataset.mytable);

SELECT * FROM ML.PREDICT(
  MODEL `my-project.mydataset.mymodel`,
  (SELECT x FROM mydataset.mytable),
  STRUCT(0.5 AS threshold)
);

-- Calls to table functions as table arguments
SELECT * FROM GAP_FILL(
  TABLE GAP_FILL(
    TABLE mydataset.mytable,
    ts_column => 'time',
    bucket_width => INTERVAL 1 MINUTE
  ),
  ts_column => 'time',
  bucket_width => INTERVAL 1 HOUR
);

SELECT * FROM mydataset.mytvf(TABLE mydataset.myothertvf(1));

-- Named arguments
SELECT * FROM mydataset.mytvf(
  input_table => TABLE mydataset.mytable,
  input_model => MODEL mydataset.mymodel
);

-- TABLE and MODEL are not reserved, so they remain valid column names
SELECT
  COUNT(table),
  COUNT(DISTINCT model),
  MAX(model.x),
  ARRAY_AGG(model IGNORE NULLS),
  CONCAT(model, table),
  myfunction(model => 1)
FROM mydataset.mytable;
