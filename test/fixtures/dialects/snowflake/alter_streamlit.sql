ALTER STREAMLIT my_streamlit SET
ROOT_LOCATION = '@stage_name/folder'
MAIN_FILE = 'main.py';

ALTER STREAMLIT my_streamlit SET
ROOT_LOCATION = '@stage_name/folder'
MAIN_FILE = 'main.py'
QUERY_WAREHOUSE = my_wh;

ALTER STREAMLIT my_streamlit SET
ROOT_LOCATION = '@stage_name/folder'
MAIN_FILE = 'main.py'
QUERY_WAREHOUSE = my_wh
comment = 'New comment for stream';

ALTER STREAMLIT my_streamlit RENAME TO new_my_streamlit;

ALTER STREAMLIT my_app
  SET QUERY_WAREHOUSE = new_warehouse;

ALTER STREAMLIT my_app SET
  RUNTIME_NAME = 'SYSTEM$ST_CONTAINER_RUNTIME_PY3_11'
  COMPUTE_POOL = my_compute_pool
  EXTERNAL_ACCESS_INTEGRATIONS = (pypi_access_integration);

ALTER STREAMLIT my_app SET
  MAIN_FILE = 'streamlit_app.py'
  TITLE = 'New title'
  IMPORTS = ('@my_stage/app/utils.py')
  SECRETS = ('cred' = my_secret);

ALTER STREAMLIT my_app UNSET SECRETS, EXTERNAL_ACCESS_INTEGRATIONS, QUERY_WAREHOUSE;

ALTER STREAMLIT IF EXISTS my_app SET COMMENT = 'new comment';
