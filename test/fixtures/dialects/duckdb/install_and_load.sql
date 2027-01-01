INSTALL httpfs;

INSTALL 'httpfs';

FORCE INSTALL httpfs;

INSTALL h3 FROM community;

INSTALL spatial FROM core_nightly;

FORCE INSTALL h3 FROM community;

INSTALL custom_ext FROM 'http://my-extension-repository';

INSTALL '/path/to/httpfs.duckdb_extension';

INSTALL spatial VERSION 'v1.1.8';

INSTALL spatial FROM core VERSION 'v1.1.8';

FORCE INSTALL 'spatial' FROM 'https://extensions.duckdb.org' VERSION 'v1.1.8';

INSTALL spatial VERSION latest;

INSTALL AND LOAD spatial;

INSTALL AND LOAD h3 FROM community;

INSTALL AND LOAD spatial FROM core VERSION 'v1.1.8';

FORCE INSTALL AND LOAD httpfs FROM core_nightly;

LOAD httpfs;

LOAD 'httpfs';

LOAD my_ext FROM my_repo;

LOAD redshift FROM aws.amazon.com;

LOAD '/path/to/httpfs.duckdb_extension';

SELECT install FROM install;
