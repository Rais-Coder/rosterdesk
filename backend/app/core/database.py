"""Explicit database factories. The caller owns engine lifetime."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Literal

from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Engine, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .config import Settings

DatabasePurpose = Literal["runtime", "migration"]
LOCAL_TARGETS = {
    "development": ("rosterdesk_dev", "rosterdesk_app", "rosterdesk_migrator"),
    "testing": ("rosterdesk_test", "rosterdesk_test_app", "rosterdesk_test_migrator"),
}
LOCAL_ADDRESSES = {"localhost": "127.0.0.1", "127.0.0.1": "127.0.0.1", "::1": "::1"}


class DatabaseConfigurationError(ValueError):
    """Safe configuration failure without connection details."""


class DatabaseOperationError(RuntimeError):
    """Safe database failure suitable for an application error boundary."""


def database_target(settings: Settings, purpose: DatabasePurpose) -> URL:
    """Resolve only the selected credential and reject unsafe connection overrides."""
    if purpose not in ("runtime", "migration"):
        raise DatabaseConfigurationError("Invalid database purpose")
    secret = (
        settings.runtime_database_url
        if purpose == "runtime"
        else settings.effective_migration_database_url
    )
    if secret is None:
        raise DatabaseConfigurationError("Explicit database credentials are required")
    try:
        url = make_url(secret.get_secret_value())
    except (SQLAlchemyError, ValueError):
        raise DatabaseConfigurationError("Invalid database configuration") from None
    if url.drivername != "postgresql+psycopg" or not url.password:
        raise DatabaseConfigurationError("Explicit Psycopg credentials are required")

    if settings.app_env in LOCAL_TARGETS:
        database, runtime, migrator = LOCAL_TARGETS[settings.app_env]
        role = runtime if purpose == "runtime" else migrator
        if (
            url.host not in LOCAL_ADDRESSES
            or url.port not in (None, 5432)
            or url.database != database
            or url.username != role
            or url.query
        ):
            raise DatabaseConfigurationError("Local database target or role is not authorized")
    else:
        role = "rosterdesk_app" if purpose == "runtime" else "rosterdesk_migrator"
        username = url.username or ""
        # Supabase poolers may append a project reference to the dedicated role.
        if username != role and not username.startswith(f"{role}."):
            raise DatabaseConfigurationError("Production requires a dedicated application role")
        if (
            url.query.get("sslmode") != "verify-full"
            or set(url.query) - {"sslmode", "sslrootcert"}
            or any(not isinstance(value, str) for value in url.query.values())
        ):
            raise DatabaseConfigurationError(
                "Production requires verified TLS and safe URL options"
            )
    return url


def _create_engine(settings: Settings, purpose: DatabasePurpose) -> Engine:
    url = database_target(settings, purpose)
    statement_timeout = 15000 if purpose == "runtime" else 60000
    connect_args = {
        "connect_timeout": 5,
        "options": (
            f"-c statement_timeout={statement_timeout} -c lock_timeout=5000 "
            "-c idle_in_transaction_session_timeout=30000 -c search_path=pg_catalog"
        ),
        "application_name": f"rosterdesk-{purpose}",
    }
    if settings.app_env in LOCAL_TARGETS:
        # Pin the address, port and TLS preference; libpq environment defaults
        # must not redirect an explicitly local development/test target.
        connect_args.update(hostaddr=LOCAL_ADDRESSES[url.host], port=5432, sslmode="prefer")
    else:
        connect_args.update(sslmode="verify-full", port=url.port or 5432)
    try:
        return create_engine(
            url,
            echo=False,
            echo_pool=False,
            hide_parameters=True,
            pool_size=3 if purpose == "runtime" else 1,
            max_overflow=0,
            pool_timeout=5,
            pool_recycle=300,
            pool_pre_ping=True,
            connect_args=connect_args,
        )
    except (SQLAlchemyError, ValueError):
        raise DatabaseConfigurationError("Database engine initialization failed") from None


def create_runtime_engine(settings: Settings) -> Engine:
    return _create_engine(settings, "runtime")


def create_migration_engine(settings: Settings) -> Engine:
    return _create_engine(settings, "migration")


@contextmanager
def session_scope(engine: Engine) -> Iterator[Session]:
    """Commit on success, roll back on failure and close the session in either case."""
    try:
        with Session(engine, expire_on_commit=False) as session, session.begin():
            yield session
    except SQLAlchemyError:
        raise DatabaseOperationError("Database operation failed") from None


def verify_production_runtime(engine: Engine, settings: Settings) -> None:
    """Fail startup if the selected Supabase project or database identity is unsafe."""
    from urllib.parse import urlsplit

    from sqlalchemy import text

    host = urlsplit(settings.supabase_url or "").hostname or ""
    if not host.endswith(".supabase.co") or host.count(".") != 2:
        raise DatabaseConfigurationError("Production requires the dedicated Supabase project URL")
    project = host.split(".")[0]
    url = database_target(settings, "runtime")
    direct = url.host == f"db.{project}.supabase.co" and url.username == "rosterdesk_app"
    pooled = (url.host or "").endswith(
        ".pooler.supabase.com"
    ) and url.username == f"rosterdesk_app.{project}"
    if url.database != "postgres" or url.port not in (None, 5432) or not (direct or pooled):
        raise DatabaseConfigurationError(
            "Production runtime target does not match configured Supabase project"
        )
    try:
        with engine.connect() as connection:
            valid = connection.execute(
                text("""
                SELECT current_database()='postgres'
                    AND current_user='rosterdesk_app' AND session_user='rosterdesk_app'
                    AND current_setting('server_version_num')::integer >= 170000
                    AND EXISTS (
                        SELECT 1 FROM pg_namespace n, pg_roles r, pg_roles m
                        WHERE n.nspname='rosterdesk' AND r.rolname='rosterdesk_app'
                          AND m.rolname='rosterdesk_migrator' AND n.nspowner=m.oid
                          AND NOT (r.rolsuper OR r.rolcreaterole OR r.rolcreatedb
                                   OR r.rolreplication OR r.rolbypassrls)
                          AND NOT EXISTS (SELECT 1 FROM pg_auth_members a WHERE a.member=r.oid)
                          AND NOT EXISTS (SELECT 1 FROM pg_database d WHERE d.datdba=r.oid)
                          AND NOT EXISTS (SELECT 1 FROM pg_namespace owned
                                          WHERE owned.nspowner=r.oid)
                    )
                    AND has_schema_privilege(current_user,'rosterdesk','USAGE')
                    AND NOT has_schema_privilege(current_user,'rosterdesk','CREATE')
                    AND has_table_privilege(current_user,'rosterdesk.workspaces','SELECT')
                    AND NOT has_table_privilege(current_user,'rosterdesk.memberships',
                                                'INSERT,UPDATE,DELETE')
                    AND NOT has_table_privilege(current_user,'rosterdesk.audit_logs',
                                                'UPDATE,DELETE,TRUNCATE')
                    AND NOT has_table_privilege(current_user,'rosterdesk.alembic_version','SELECT')
            """)
            ).scalar_one()
    except SQLAlchemyError:
        raise DatabaseConfigurationError("Production runtime preflight failed") from None
    if valid is not True:
        raise DatabaseConfigurationError("Production runtime identity or grants failed preflight")
