-- Compatibility bootstrap for psql; the numbered file is the source of truth.
-- Prefer: python -m steel_prices migrate (also tracks applied migrations).
\set ON_ERROR_STOP on
BEGIN;
\ir migrations/001_create_tgju_tables.sql
COMMIT;
