-- Dedicated Supabase project only; run as its authenticated postgres administrator.
BEGIN;
SET LOCAL search_path = pg_catalog;
DO $$ BEGIN
    IF current_database() <> 'postgres' OR current_user <> 'postgres' OR session_user <> 'postgres'
       OR current_setting('server_version_num')::integer < 170000
       OR NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'auth')
       OR EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'rosterdesk')
       OR EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('rosterdesk_migrator','rosterdesk_app'))
    THEN RAISE EXCEPTION 'Unexpected production target or existing application roles/schema'; END IF;
END; $$;

CREATE ROLE rosterdesk_migrator LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOINHERIT NOREPLICATION NOBYPASSRLS;
CREATE ROLE rosterdesk_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOINHERIT NOREPLICATION NOBYPASSRLS;
-- PostgreSQL 17 automatically grants the creating CREATEROLE identity ADMIN,
-- with INHERIT and SET disabled. Temporarily grant SET only for schema creation.
GRANT rosterdesk_migrator TO postgres WITH INHERIT FALSE, SET TRUE GRANTED BY postgres;
CREATE SCHEMA rosterdesk AUTHORIZATION rosterdesk_migrator;
SET LOCAL ROLE rosterdesk_migrator;
REVOKE ALL ON SCHEMA rosterdesk FROM PUBLIC, anon, authenticated, service_role, rosterdesk_app;
GRANT USAGE ON SCHEMA rosterdesk TO rosterdesk_app;
RESET ROLE;
REVOKE rosterdesk_migrator FROM postgres GRANTED BY postgres;
GRANT CONNECT ON DATABASE postgres TO rosterdesk_migrator, rosterdesk_app;

DO $$ BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_namespace n, pg_roles m, pg_roles r
        WHERE n.nspname = 'rosterdesk'
          AND m.rolname = 'rosterdesk_migrator' AND r.rolname = 'rosterdesk_app'
          AND n.nspowner = m.oid AND n.nspowner <> r.oid
          AND m.rolcanlogin AND r.rolcanlogin
          AND NOT (m.rolsuper OR m.rolcreaterole OR m.rolcreatedb OR m.rolreplication OR m.rolbypassrls)
          AND NOT (r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication OR r.rolbypassrls)
          AND NOT EXISTS (SELECT 1 FROM pg_auth_members a WHERE a.member IN (m.oid,r.oid))
          AND has_database_privilege(r.oid,current_database(),'CONNECT')
          AND has_database_privilege(m.oid,current_database(),'CONNECT')
          AND has_schema_privilege(r.oid,n.oid,'USAGE')
          AND NOT has_schema_privilege(r.oid,n.oid,'CREATE')
    )
       OR has_schema_privilege('anon','rosterdesk','USAGE')
       OR has_schema_privilege('authenticated','rosterdesk','USAGE')
       OR has_schema_privilege('service_role','rosterdesk','USAGE')
    THEN RAISE EXCEPTION 'Production role or private schema verification failed'; END IF;
END; $$;
COMMIT;
-- Set distinct strong passwords using psql interactive password prompts:
-- \password rosterdesk_migrator
-- \password rosterdesk_app
