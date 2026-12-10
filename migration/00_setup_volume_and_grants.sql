-- 00 Volume and permissions for the Guinea Climate Coverage app.
-- Run once in a Databricks SQL editor or notebook as a user who owns schema prd_mega.sgpbpi163.
-- Replace <app-service-principal> with the application (client) ID of the service principal the app uses.

CREATE VOLUME IF NOT EXISTS prd_mega.sgpbpi163.pimai_guinea_files
  COMMENT 'Guinea Climate Coverage: assessment documents, table exports and reference data';

GRANT USE CATALOG ON CATALOG prd_mega TO `<app-service-principal>`;
GRANT USE SCHEMA ON SCHEMA prd_mega.sgpbpi163 TO `<app-service-principal>`;
GRANT READ VOLUME ON VOLUME prd_mega.sgpbpi163.pimai_guinea_files TO `<app-service-principal>`;
-- After 01_create_tables.sql (SELECT on each table, or on the whole schema):
-- GRANT SELECT ON SCHEMA prd_mega.sgpbpi163 TO `<app-service-principal>`;
-- The service principal also needs CAN USE on the SQL warehouse set in DATABRICKS_HTTP_PATH.
