-- CREATE RECIPIENT. https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-create-recipient
CREATE RECIPIENT other_org;

CREATE RECIPIENT IF NOT EXISTS other_org COMMENT 'This is Other Corp';

CREATE RECIPIENT other_databricks_org USING ID 'azure:westus:f12dcb34-5678-9d4c-1234-c5ac67f8b90a';

CREATE RECIPIENT `Center for Disease Control` PROPERTIES ('country' = 'US');

CREATE RECIPIENT IF NOT EXISTS other_databricks_org
USING ID 'azure:westus:f12dcb34-5678-9d4c-1234-c5ac67f8b90a'
COMMENT 'This is Other Corp'
PROPERTIES ('country' = 'US', org.region 'west', team = 'sales');
