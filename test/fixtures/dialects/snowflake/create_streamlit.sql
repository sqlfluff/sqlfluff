CREATE STREAMLIT new_streamlit
ROOT_LOCATION = '@stage_name/folder'
MAIN_FILE = 'main.py';

CREATE OR REPLACE STREAMLIT new_streamlit
ROOT_LOCATION = '@stage_name/folder'
MAIN_FILE = 'main.py';

CREATE STREAMLIT new_streamlit
ROOT_LOCATION = '@stage_name/folder'
MAIN_FILE = 'main.py'
QUERY_WAREHOUSE = my_wh;

CREATE OR REPLACE STREAMLIT new_streamlit
ROOT_LOCATION = '@stage_name/folder'
MAIN_FILE = 'main.py'
QUERY_WAREHOUSE = my_wh;

CREATE STREAMLIT new_streamlit
ROOT_LOCATION = '@stage_name/folder'
MAIN_FILE = 'main.py'
QUERY_WAREHOUSE = my_wh
COMMENT = 'amazing comment';

CREATE OR REPLACE STREAMLIT new_streamlit
ROOT_LOCATION = '@stage_name/folder'
MAIN_FILE = 'main.py'
QUERY_WAREHOUSE = my_wh
COMMENT = 'amazing comment';

CREATE STREAMLIT new_streamlit
ROOT_LOCATION = '@stage_name/folder'
MAIN_FILE = 'main.py'
TITLE = 'amazing title';

CREATE STREAMLIT hello_streamlit
  QUERY_WAREHOUSE = my_warehouse;

CREATE STREAMLIT hello_streamlit
  RUNTIME_NAME = 'SYSTEM$ST_CONTAINER_RUNTIME_PY3_11'
  COMPUTE_POOL = my_compute_pool
  QUERY_WAREHOUSE = my_warehouse;

CREATE STREAMLIT hello_streamlit
  FROM @streamlit_db.streamlit_schema.streamlit_stage
  MAIN_FILE = 'streamlit_main.py'
  QUERY_WAREHOUSE = my_warehouse;

CREATE OR REPLACE STREAMLIT my_app
  FROM @my_stage/app
  MAIN_FILE = 'streamlit_app.py'
  QUERY_WAREHOUSE = my_warehouse
  COMMENT = 'my comment'
  TITLE = 'My App'
  IMPORTS = ('@my_stage/app/utils.py', '@my_stage/app/lib')
  EXTERNAL_ACCESS_INTEGRATIONS = (pypi_access_integration)
  SECRETS = ('my_secret' = my_db.my_schema.my_secret);

CREATE STREAMLIT my_app
  RUNTIME_NAME = 'SYSTEM$ST_CONTAINER_RUNTIME_PY3_11'
  COMPUTE_POOL = my_compute_pool
  EXTERNAL_ACCESS_INTEGRATIONS = (pypi_access_integration)
  SECRETS = ('cred' = my_secret, 'cred2' = my_db.my_schema.other_secret);
