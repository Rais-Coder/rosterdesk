"""Generate the production SQL review artifact offline from the frozen initial revision."""

from io import StringIO
from pathlib import Path
from types import SimpleNamespace

from alembic import command
from alembic.config import Config

ROOT = Path(__file__).resolve().parents[1]

PRODUCTION_GUARD = """
SET LOCAL search_path = pg_catalog;
DO $$ BEGIN
    IF current_database() <> 'postgres'
       OR current_user <> 'rosterdesk_migrator'
       OR session_user <> 'rosterdesk_migrator'
       OR current_setting('server_version_num')::integer < 170000
       OR NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'auth')
       OR NOT EXISTS (
           SELECT 1 FROM pg_namespace n, pg_roles m, pg_roles r
           WHERE n.nspname = 'rosterdesk'
             AND m.rolname = 'rosterdesk_migrator' AND r.rolname = 'rosterdesk_app'
             AND n.nspowner = m.oid AND n.nspowner <> r.oid
             AND m.rolcanlogin AND r.rolcanlogin
             AND NOT (m.rolsuper OR m.rolcreaterole OR m.rolcreatedb OR m.rolreplication OR m.rolbypassrls)
             AND NOT (r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication OR r.rolbypassrls)
             AND has_schema_privilege(r.oid,n.oid,'USAGE')
             AND NOT has_schema_privilege(r.oid,n.oid,'CREATE')
             AND NOT EXISTS (SELECT 1 FROM pg_auth_members a WHERE a.member IN (m.oid,r.oid))
             AND NOT EXISTS (SELECT 1 FROM pg_database d WHERE d.datdba = r.oid)
             AND NOT EXISTS (SELECT 1 FROM pg_namespace other WHERE other.nspowner = r.oid)
             AND NOT EXISTS (SELECT 1 FROM pg_default_acl d WHERE d.defaclrole = m.oid)
       )
       OR has_schema_privilege('anon','rosterdesk','USAGE')
       OR has_schema_privilege('authenticated','rosterdesk','USAGE')
       OR has_schema_privilege('service_role','rosterdesk','USAGE')
    THEN RAISE EXCEPTION 'Production migration identity or private schema preflight failed'; END IF;
    PERFORM pg_advisory_xact_lock(20261218, 1);
    IF EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='rosterdesk')
       OR EXISTS (SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='rosterdesk')
       OR EXISTS (SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace WHERE n.nspname='rosterdesk')
    THEN RAISE EXCEPTION 'Production initial migration requires empty private schema'; END IF;
END; $$;
"""

POSTFLIGHT = """
DO $$ BEGIN
    IF (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='rosterdesk' AND c.relkind='r') <> 24
       OR (SELECT version_num FROM rosterdesk.alembic_version) <> '20261218_01'
       OR has_table_privilege('rosterdesk_app','rosterdesk.alembic_version','SELECT')
       OR has_table_privilege('rosterdesk_app','rosterdesk.audit_logs','UPDATE')
       OR has_table_privilege('rosterdesk_app','rosterdesk.audit_logs','DELETE')
       OR EXISTS (
           SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
           WHERE n.nspname='rosterdesk' AND c.relkind='r'
             AND (c.relowner <> (SELECT oid FROM pg_roles WHERE rolname='rosterdesk_migrator')
                  OR has_table_privilege('anon',c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                  OR has_table_privilege('authenticated',c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                  OR has_table_privilege('service_role',c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER'))
       )
    THEN RAISE EXCEPTION 'Production migration postflight failed'; END IF;
END; $$;
"""


def render_sql() -> str:
    output = StringIO()
    config = Config(str(ROOT / "backend/alembic.ini"), output_buffer=output)
    config.cmd_opts = SimpleNamespace(
        x=["environment=development", "database=rosterdesk_dev"]
    )
    command.upgrade(config, "head", sql=True)
    sql = output.getvalue()
    first, after = (
        sql.index("DO $$"),
        sql.index("CREATE TABLE rosterdesk.alembic_version"),
    )
    if not sql.startswith("BEGIN;") or not sql.rstrip().endswith("COMMIT;"):
        raise ValueError("Unexpected offline revision output")
    production = sql[:first] + PRODUCTION_GUARD.strip() + "\n\n" + sql[after:]
    production = (
        production.rstrip().removesuffix("COMMIT;")
        + POSTFLIGHT.strip()
        + "\n\nCOMMIT;\n"
    )
    return "\n".join(line.rstrip() for line in production.splitlines()) + "\n"


def main():
    target = ROOT / "backend/migrations/production-initial-review.sql"
    target.write_text(render_sql(), encoding="utf-8")
    print(
        "Prepared production SQL review artifact; no connection or migration executed."
    )


if __name__ == "__main__":
    main()
