CREATE FUNCTION mydataset.remoteMultiplyInputs(x FLOAT64, y FLOAT64)
RETURNS FLOAT64
REMOTE WITH CONNECTION us.myconnection
OPTIONS(endpoint="https://us-central1-myproject.cloudfunctions.net/multiply");

CREATE TEMP FUNCTION tempRemoteMultiplyInputs(x FLOAT64, y FLOAT64)
RETURNS FLOAT64
REMOTE WITH CONNECTION us.myconnection
OPTIONS(endpoint="https://us-central1-myproject.cloudfunctions.net/multiply");

-- Connection name with project, location and name
CREATE OR REPLACE FUNCTION myproject.mydataset.remote_add(x INT64, y INT64)
RETURNS INT64
REMOTE WITH CONNECTION myproject.us.myconnection
OPTIONS (
  endpoint = 'https://us-central1-myproject.cloudfunctions.net/add',
  max_batching_rows = 50
);

-- Whole connection name in backticks
CREATE FUNCTION IF NOT EXISTS `my-project.mydataset`.encrypt(x BYTES)
RETURNS BYTES
REMOTE WITH CONNECTION `my-project.us-central1.my-connection`
OPTIONS (
  endpoint = 'https://us-central1-myproject.cloudfunctions.net/encrypt',
  user_defined_context = [("mode", "encryption"), ("version", "1")]
);

-- Each part in backticks, or a dash outside backticks
CREATE FUNCTION mydataset.quoted_parts(x INT64)
RETURNS INT64
REMOTE WITH CONNECTION `my-project`.`us-central1`.`my-connection`
OPTIONS (endpoint = 'https://us-central1-myproject.cloudfunctions.net/f');

CREATE FUNCTION mydataset.unquoted_location(x INT64)
RETURNS INT64
REMOTE WITH CONNECTION `my-project`.us-central1.`my-connection`
OPTIONS (endpoint = 'https://us-central1-myproject.cloudfunctions.net/f');

-- Without OPTIONS
CREATE FUNCTION mydataset.no_options()
RETURNS INT64
REMOTE WITH CONNECTION myconnection;
