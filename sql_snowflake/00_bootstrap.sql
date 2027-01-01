-- Gate 6 live bootstrap, extended at Gate 7 with a separate dev database.
-- Prod is TEXAS_FLOOD. Dev is TEXAS_FLOOD_DEV with the same schema names.
-- Run the whole file in Snowsight as the account's first user, who holds ACCOUNTADMIN.
-- Safe to run again: objects are created only if missing, then their settings are applied.
-- ACCOUNTADMIN is used only for the resource monitor at the end. Daily work uses the three TF roles.

-- 1. Roles and the dbt service user.
use role useradmin;

create role if not exists tf_loader comment = 'Loads raw batches';
create role if not exists tf_transformer comment = 'Runs dbt';
create role if not exists tf_reader comment = 'Reads marts';

-- No password. The public key is registered separately: see docs/snowflake_key_pair.md.
create user if not exists tf_dbt_svc type = service comment = 'Key pair login for dbt and the load script';

use role securityadmin;

grant role tf_loader to role sysadmin;
grant role tf_transformer to role sysadmin;
grant role tf_reader to role sysadmin;
grant role tf_loader to user tf_dbt_svc;
grant role tf_transformer to user tf_dbt_svc;

-- 2. Warehouses, database and schemas.
use role sysadmin;

create warehouse if not exists tf_load_wh warehouse_type = standard initially_suspended = true;
create warehouse if not exists tf_transform_wh warehouse_type = standard initially_suspended = true;
create warehouse if not exists tf_bi_wh warehouse_type = standard initially_suspended = true;

alter warehouse tf_load_wh set warehouse_type = standard warehouse_size = 'XSMALL' auto_suspend = 60 auto_resume = true;
alter warehouse tf_transform_wh set warehouse_type = standard warehouse_size = 'XSMALL' auto_suspend = 60 auto_resume = true;
alter warehouse tf_bi_wh set warehouse_type = standard warehouse_size = 'XSMALL' auto_suspend = 60 auto_resume = true;

create database if not exists texas_flood;
create schema if not exists texas_flood.raw;
create schema if not exists texas_flood.staging;
create schema if not exists texas_flood.intermediate;
create schema if not exists texas_flood.marts;
create schema if not exists texas_flood.snapshots;
create schema if not exists texas_flood.semantic;
create schema if not exists texas_flood.admin;

-- Dev database: same schemas, separate data. dbt target snowflake_dev points here,
-- snowflake_prod and snowflake point at TEXAS_FLOOD above.
create database if not exists texas_flood_dev;
create schema if not exists texas_flood_dev.raw;
create schema if not exists texas_flood_dev.staging;
create schema if not exists texas_flood_dev.intermediate;
create schema if not exists texas_flood_dev.marts;
create schema if not exists texas_flood_dev.snapshots;
create schema if not exists texas_flood_dev.semantic;
create schema if not exists texas_flood_dev.admin;

-- Query tags. Snowflake sets parameters on accounts, users and sessions, not on roles, so the default sits on
-- the service user. dbt overrides it with tx_flood:dbt, the load script with tx_flood:load.
use role useradmin;
alter user tf_dbt_svc set
    default_role = tf_transformer
    default_warehouse = tf_transform_wh
    default_namespace = 'TEXAS_FLOOD.STAGING'
    query_tag = 'tx_flood:adhoc';

-- 3. Least privilege grants.
use role securityadmin;

grant usage on database texas_flood to role tf_loader;
grant usage on database texas_flood to role tf_transformer;
grant usage on database texas_flood to role tf_reader;
grant usage on database texas_flood_dev to role tf_loader;
grant usage on database texas_flood_dev to role tf_transformer;
grant usage on database texas_flood_dev to role tf_reader;

grant usage on warehouse tf_load_wh to role tf_loader;
grant usage on warehouse tf_transform_wh to role tf_transformer;
grant usage on warehouse tf_bi_wh to role tf_reader;

-- Loader: writes RAW and its load log in ADMIN.
grant usage, create table, create stage, create file format on schema texas_flood.raw to role tf_loader;
grant usage, create table on schema texas_flood.admin to role tf_loader;

-- Transformer: reads RAW, builds everything downstream. It owns what it creates.
grant usage on schema texas_flood.raw to role tf_transformer;
grant select on all tables in schema texas_flood.raw to role tf_transformer;
grant select on future tables in schema texas_flood.raw to role tf_transformer;
grant usage, create table, create view on schema texas_flood.staging to role tf_transformer;
grant usage, create table, create view on schema texas_flood.intermediate to role tf_transformer;
grant usage, create table, create view on schema texas_flood.marts to role tf_transformer;
grant usage, create table, create view on schema texas_flood.snapshots to role tf_transformer;
grant usage, create table, create view, create semantic view on schema texas_flood.semantic to role tf_transformer;

-- Reader: marts and the semantic layer only. Future grants cover the tables dbt replaces.
grant usage on schema texas_flood.marts to role tf_reader;
grant usage on schema texas_flood.semantic to role tf_reader;
grant select on all tables in schema texas_flood.marts to role tf_reader;
grant select on future tables in schema texas_flood.marts to role tf_reader;
grant select on all views in schema texas_flood.marts to role tf_reader;
grant select on future views in schema texas_flood.marts to role tf_reader;
grant select on all views in schema texas_flood.semantic to role tf_reader;
grant select on future views in schema texas_flood.semantic to role tf_reader;

-- Dev database grants mirror prod. Loader writes RAW and ADMIN, transformer builds
-- downstream, reader sees MARTS, SNAPSHOTS history and SEMANTIC only.
grant usage, create table, create stage, create file format on schema texas_flood_dev.raw to role tf_loader;
grant usage, create table on schema texas_flood_dev.admin to role tf_loader;
grant usage on schema texas_flood_dev.raw to role tf_transformer;
grant select on all tables in schema texas_flood_dev.raw to role tf_transformer;
grant select on future tables in schema texas_flood_dev.raw to role tf_transformer;
grant usage, create table, create view on schema texas_flood_dev.staging to role tf_transformer;
grant usage, create table, create view on schema texas_flood_dev.intermediate to role tf_transformer;
grant usage, create table, create view on schema texas_flood_dev.marts to role tf_transformer;
grant usage, create table, create view on schema texas_flood_dev.snapshots to role tf_transformer;
grant usage, create table, create view, create semantic view on schema texas_flood_dev.semantic to role tf_transformer;
grant usage on schema texas_flood_dev.marts to role tf_reader;
grant usage on schema texas_flood_dev.snapshots to role tf_reader;
grant usage on schema texas_flood_dev.semantic to role tf_reader;
grant select on all tables in schema texas_flood_dev.marts to role tf_reader;
grant select on future tables in schema texas_flood_dev.marts to role tf_reader;
grant select on all tables in schema texas_flood_dev.snapshots to role tf_reader;
grant select on future tables in schema texas_flood_dev.snapshots to role tf_reader;
grant select on all views in schema texas_flood_dev.semantic to role tf_reader;
grant select on future views in schema texas_flood_dev.semantic to role tf_reader;
grant usage on schema texas_flood.snapshots to role tf_reader;
grant select on all tables in schema texas_flood.snapshots to role tf_reader;
grant select on future tables in schema texas_flood.snapshots to role tf_reader;

-- 4. Resource monitor: one 20 credit quota shared by the three warehouses, for the whole trial.
-- It watches warehouses only, not serverless features.
use role accountadmin;

create resource monitor if not exists tf_trial_monitor with
    credit_quota = 20
    frequency = never
    start_timestamp = immediately
    triggers on 50 percent do notify
             on 75 percent do notify
             on 90 percent do suspend
             on 100 percent do suspend_immediate;

alter resource monitor tf_trial_monitor set
    credit_quota = 20
    triggers on 50 percent do notify
             on 75 percent do notify
             on 90 percent do suspend
             on 100 percent do suspend_immediate;

alter warehouse tf_load_wh set resource_monitor = tf_trial_monitor;
alter warehouse tf_transform_wh set resource_monitor = tf_trial_monitor;
alter warehouse tf_bi_wh set resource_monitor = tf_trial_monitor;

use role sysadmin;
