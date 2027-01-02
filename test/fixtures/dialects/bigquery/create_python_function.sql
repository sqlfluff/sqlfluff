CREATE FUNCTION mydataset.multiplyInputs(x FLOAT64, y FLOAT64)
RETURNS FLOAT64
LANGUAGE python
OPTIONS(entry_point='multiply', runtime_version='python-3.11')
AS r"""
def multiply(x, y):
  return x * y
""";

CREATE FUNCTION `my-project.mydataset`.translate_to_es(x STRING)
RETURNS STRING LANGUAGE python
WITH CONNECTION `my-project.us.my-connection`
OPTIONS (
  entry_point='do_translate',
  runtime_version='python-3.11',
  packages=['google-cloud-translate>=3.11', 'google-api-core']
)
AS r"""
def do_translate(x):
  return x
""";

CREATE OR REPLACE FUNCTION mydataset.with_volume(x STRING)
RETURNS STRING
LANGUAGE python
WITH CONNECTION `my-project`.us-central1.`my-connection`
OPTIONS (
  entry_point="python_func",
  runtime_version="python-3.11",
  volume_mounts=['{"source_path": "gs://my-bucket", "mount_path": "/mnt"}']
)
AS r"""
def python_func(x):
  return x
""";
