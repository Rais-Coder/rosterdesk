-- REVIEW BEFORE EXECUTION. Run only on the dedicated approved Supabase project
-- as the trusted database administrator. No passwords appear in this file.
BEGIN;
CREATE ROLE rosterdesk_migrator LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOINHERIT NOREPLICATION NOBYPASSRLS;
CREATE ROLE rosterdesk_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOINHERIT NOREPLICATION NOBYPASSRLS;
GRANT rosterdesk_migrator TO postgres;
CREATE SCHEMA rosterdesk AUTHORIZATION rosterdesk_migrator;
SET LOCAL ROLE rosterdesk_migrator;
REVOKE ALL ON SCHEMA rosterdesk FROM PUBLIC, anon, authenticated, service_role, rosterdesk_app;
GRANT USAGE ON SCHEMA rosterdesk TO rosterdesk_app;
RESET ROLE;
REVOKE rosterdesk_migrator FROM postgres;
GRANT CONNECT ON DATABASE postgres TO rosterdesk_migrator, rosterdesk_app;
COMMIT;
-- Set distinct strong passwords using psql's interactive password prompts:
-- \password rosterdesk_migrator
-- \password rosterdesk_app
