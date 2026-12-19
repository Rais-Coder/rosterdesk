"""G2-D local migration targets and read-only identity/state preflight."""

from sqlalchemy import Connection, text

from ..models import Base
from .database import LOCAL_TARGETS, DatabaseConfigurationError

SCHEMA = "rosterdesk"
INITIAL_REVISION = "20261218_01"
APP_TABLES = frozenset(table.name for table in Base.metadata.tables.values())
VERSION_TABLE = "alembic_version"


def validate_target(environment: str | None, database: str | None) -> str:
    if environment not in LOCAL_TARGETS or database != LOCAL_TARGETS[environment][0]:
        raise DatabaseConfigurationError("Explicit matching local migration target is required")
    return environment


def include_name(name, type_, parent_names):
    if type_ == "schema":
        return name == SCHEMA
    if type_ == "table":
        return parent_names.get("schema_name") == SCHEMA and name in APP_TABLES
    return True


def include_object(obj, name, type_, reflected, compare_to):
    if type_ == "table":
        return obj.schema == SCHEMA and name in APP_TABLES
    table = getattr(obj, "table", None)
    return table is None or (table.schema == SCHEMA and table.name in APP_TABLES)


def offline_preflight_sql(environment: str) -> str:
    """Guard exported SQL before Alembic can create its version table."""
    database, _, migrator = LOCAL_TARGETS[environment]
    validate_target(environment, database)
    sql = """
        DO $$ BEGIN
            IF current_database() <> 'rosterdesk_test'
               OR current_user <> 'rosterdesk_test_migrator'
               OR session_user <> 'rosterdesk_test_migrator'
               OR NOT EXISTS (
                   SELECT 1 FROM pg_namespace n JOIN pg_roles r ON r.oid = n.nspowner
                   WHERE n.nspname = 'rosterdesk' AND r.rolname = current_user
                     AND NOT (r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR
                              r.rolreplication OR r.rolbypassrls)
               ) THEN RAISE EXCEPTION 'Invalid migration target'; END IF;
            PERFORM pg_advisory_xact_lock(20261218, 1);
            IF EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                       WHERE n.nspname = 'rosterdesk'
                          OR (n.nspname <> 'information_schema' AND left(n.nspname, 3) <> 'pg_'
                              AND c.relkind IN ('r','p','v','m','f','S')))
               OR EXISTS (SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
                          WHERE n.nspname = 'rosterdesk')
               OR EXISTS (SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace
                          WHERE n.nspname = 'rosterdesk')
            THEN RAISE EXCEPTION 'Initial migration requires empty schema'; END IF;
        END; $$
    """
    if environment == "development":
        sql = sql.replace("rosterdesk_test_migrator", migrator).replace("rosterdesk_test", database)
        sql = sql.replace(
            "OR NOT EXISTS (\n                   SELECT 1 FROM pg_namespace",
            "OR NOT EXISTS (SELECT 1 FROM pg_database d JOIN pg_roles r ON r.oid = d.datdba "
            "WHERE d.datname = current_database() AND r.rolname = current_user)\n               "
            "OR NOT EXISTS (\n                   SELECT 1 FROM pg_namespace",
        )
    return sql


def preflight(connection: Connection, environment: str, purpose: str) -> None:
    database, runtime, migrator = LOCAL_TARGETS[environment]
    validate_target(environment, database)
    if purpose not in {"upgrade", "check"}:
        raise DatabaseConfigurationError("Unsupported online migration operation")
    # Lock this dedicated database migration workflow until the transaction finishes.
    connection.execute(text("SELECT pg_advisory_xact_lock(20261218, 1)"))
    state = (
        connection.execute(
            text("""
            SELECT current_database() = :db AS database_matches,
                   current_user = :migrator AND session_user = :migrator AS role_matches,
                   n.nspowner = m.oid AS schema_owned,
                   (:db <> 'rosterdesk_dev' OR EXISTS (
                       SELECT 1 FROM pg_database d WHERE d.datname = :db AND d.datdba = m.oid
                   )) AS database_owner_matches,
                   NOT (m.rolsuper OR m.rolcreaterole OR m.rolcreatedb OR
                        m.rolreplication OR m.rolbypassrls) AS migration_restricted,
                   NOT (r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR
                        r.rolreplication OR r.rolbypassrls) AS runtime_restricted,
                   n.nspowner <> r.oid AS runtime_not_owner,
                   has_schema_privilege(r.oid, n.oid, 'USAGE') AS runtime_usage,
                   NOT has_schema_privilege(r.oid, n.oid, 'CREATE') AS runtime_no_create,
                   NOT EXISTS (
                       SELECT 1 FROM pg_roles inherited
                       WHERE inherited.oid <> r.oid
                         AND inherited.rolname <> 'pg_database_owner'
                         AND pg_has_role(r.oid, inherited.oid, 'MEMBER')
                   ) AS runtime_no_memberships,
                   NOT EXISTS (
                       SELECT 1 FROM pg_database d WHERE d.datdba = r.oid
                   ) AS runtime_no_db_ownership,
                   NOT EXISTS (
                       SELECT 1 FROM pg_roles inherited
                       WHERE inherited.oid <> m.oid
                         AND inherited.rolname <> 'pg_database_owner'
                         AND pg_has_role(m.oid, inherited.oid, 'MEMBER')
                   ) AS migrator_no_memberships
            FROM pg_namespace n, pg_roles m, pg_roles r
            WHERE n.nspname = 'rosterdesk' AND m.rolname = :migrator AND r.rolname = :runtime
        """),
            {"db": database, "runtime": runtime, "migrator": migrator},
        )
        .mappings()
        .one_or_none()
    )
    if state is None or not all(value is True for value in state.values()):
        raise DatabaseConfigurationError("Migration identity, ownership or privilege check failed")

    objects = set(
        connection.execute(
            text("""
        SELECT n.nspname, c.relname, c.relkind
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname <> 'information_schema' AND left(n.nspname, 3) <> 'pg_'
          AND c.relkind IN ('r','p','v','m','f','S')
    """)
        ).tuples()
    )
    if purpose == "upgrade":
        extras = connection.execute(
            text("""
            SELECT EXISTS(SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                          WHERE n.nspname = 'rosterdesk')
                OR EXISTS(SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
                          WHERE n.nspname = 'rosterdesk')
                OR EXISTS(SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace
                          WHERE n.nspname = 'rosterdesk')
        """)
        ).scalar_one()
        if objects or extras:
            raise DatabaseConfigurationError(
                "Initial migration requires an empty application schema"
            )
    else:
        expected = {(SCHEMA, name, "r") for name in APP_TABLES | {VERSION_TABLE}}
        if objects != expected:
            raise DatabaseConfigurationError("Unexpected database objects during drift check")
        versions = (
            connection.execute(text("SELECT version_num FROM rosterdesk.alembic_version"))
            .scalars()
            .all()
        )
        if versions != [INITIAL_REVISION]:
            raise DatabaseConfigurationError("Unexpected Alembic migration revision")
