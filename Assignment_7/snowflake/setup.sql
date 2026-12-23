-- Only needed if your Snowflake account doesn't have the dbt-class setup yet.
-- Run once in a Snowsight worksheet as ACCOUNTADMIN.
-- FoodRush then creates its own schemas inside ANALYTICS: FOODRUSH_RAW, FOODRUSH_STAGING,
-- FOODRUSH_MARTS and FOODRUSH_SNAPSHOTS.
use role ACCOUNTADMIN;

create warehouse if not exists TRANSFORM_WH
  warehouse_size = 'XSMALL' auto_suspend = 60 auto_resume = true initially_suspended = true;
create database if not exists ANALYTICS;

create role if not exists TRANSFORMER;
grant usage on warehouse TRANSFORM_WH to role TRANSFORMER;
grant all on database ANALYTICS to role TRANSFORMER;
grant role TRANSFORMER to user DBT_USER;   -- the user from dbt/tpch_analytics/setup/02_key_pair_auth.md
