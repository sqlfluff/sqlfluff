-- Add a version from a stage, with git metadata
ALTER DBT PROJECT my_db.my_schema.my_dbt_project
    ADD VERSION FROM @my_db.my_schema.my_stage
    GIT_COMMIT = '3f2a1c9'
    GIT_BRANCH = 'main'
    GIT_URL = 'https://github.com/my-org/my-dbt-repo.git';

ALTER DBT PROJECT IF EXISTS my_dbt_project ADD VERSION FROM @my_stage;

-- Change the dbt version
ALTER DBT PROJECT my_dbt_project SET DBT_VERSION = '1.12.3';
