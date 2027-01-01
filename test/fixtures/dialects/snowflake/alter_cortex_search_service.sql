ALTER CORTEX SEARCH SERVICE mysvc SET WAREHOUSE = my_new_wh;
ALTER CORTEX SEARCH SERVICE mysvc SET COMMENT = 'new_comment';
ALTER CORTEX SEARCH SERVICE mysvc set target_lag = '1 hour';
ALTER CORTEX SEARCH SERVICE mysvc SUSPEND SERVING;
alter cortex search service mysvc resume indexing;
alter cortex search service if exists mysvc suspend indexing;
ALTER CORTEX SEARCH SERVICE mysvc REFRESH;
ALTER CORTEX SEARCH SERVICE IF EXISTS mysvc REFRESH;
ALTER CORTEX SEARCH SERVICE mysvc SET WAREHOUSE = my_new_wh;
ALTER CORTEX SEARCH SERVICE mysvc SET COMMENT = 'new_comment' target_lag = '1 hour';
ALTER CORTEX SEARCH SERVICE mysvc
ADD SCORING PROFILE IF NOT EXISTS myprofile
'{
    "functions": {
      "myprofile_boosts": [
        { "column": "EXAMPLE_COLUMN", "weight": 10 }
      ]
    }
  }' ;
ALTER CORTEX SEARCH SERVICE mysvc
DROP SCORING PROFILE IF EXISTS myprofile;

ALTER CORTEX SEARCH SERVICE mysvc SUSPEND;
ALTER CORTEX SEARCH SERVICE IF EXISTS mysvc RESUME;
ALTER CORTEX SEARCH SERVICE mysvc SET PRIMARY KEY = (doc_id, chunk_id);
ALTER CORTEX SEARCH SERVICE mysvc SET PRIMARY KEY = (id);
ALTER CORTEX SEARCH SERVICE mysvc UNSET PRIMARY KEY;
