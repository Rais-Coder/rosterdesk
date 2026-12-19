"""Opt-in, read-only verification of the two local RosterDesk databases."""

import os
from pathlib import Path

import psycopg
from dotenv import dotenv_values
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .config import Settings
from .database import (
    LOCAL_ADDRESSES,
    LOCAL_TARGETS,
    DatabaseConfigurationError,
    DatabasePurpose,
    create_migration_engine,
    create_runtime_engine,
    database_target,
)

DATABASE_KEYS = (
    "DATABASE_URL",
    "MIGRATION_DATABASE_URL",
    "TEST_DATABASE_URL",
    "TEST_MIGRATION_DATABASE_URL",
)


def local_verification_settings(environment: str, env_file: Path | None = None) -> Settings:
    """Read credentials only on an explicit user verification invocation."""
    if environment not in LOCAL_TARGETS:
        raise DatabaseConfigurationError("Verification is limited to local RosterDesk databases")
    if env_file is not None:
        if not env_file.is_file():
            raise DatabaseConfigurationError("Explicit configuration file is unavailable")
        source = dotenv_values(env_file, interpolate=False)
    else:
        source = os.environ
    # Explicit None values prevent fallback to an unrelated credential source.
    values = {key.lower(): source.get(key) or None for key in DATABASE_KEYS}
    return Settings(app_env=environment, **values)


def verify_local_role(settings: Settings, purpose: DatabasePurpose) -> dict[str, bool | int | str]:
    """Return safe evidence; never include a URL, password or driver error message."""
    if settings.app_env not in LOCAL_TARGETS:
        raise DatabaseConfigurationError("Verification is limited to local RosterDesk databases")
    url = database_target(settings, purpose)
    expected_database, runtime, migrator = LOCAL_TARGETS[settings.app_env]
    expected_user = runtime if purpose == "runtime" else migrator
    other_database = (
        "rosterdesk_test" if expected_database == "rosterdesk_dev" else "rosterdesk_dev"
    )
    result = {"database": expected_database, "role": expected_user, "connected": False}
    factory = create_runtime_engine if purpose == "runtime" else create_migration_engine
    engine = factory(settings)
    try:
        with engine.connect() as connection:
            result["connected"] = True
            connection.execute(text("SET TRANSACTION READ ONLY"))
            row = (
                connection.execute(
                    text("""
                    SELECT current_setting('server_version_num')::integer AS version_number,
                           current_database() = :database AS database_matches,
                           current_user = :role AND session_user = :role AS role_matches,
                           has_database_privilege(current_user, :other, 'CONNECT') AS cross_grant,
                           has_schema_privilege(current_user, n.oid, 'USAGE') AS schema_usage,
                           has_schema_privilege(current_user, n.oid, 'CREATE') AS schema_create,
                           n.nspowner = r.oid AS owns_schema,
                           EXISTS (SELECT 1 FROM pg_database d WHERE d.datdba = r.oid)
                               AS owns_any_database,
                           EXISTS (SELECT 1 FROM pg_namespace ns WHERE ns.nspowner = r.oid)
                               AS owns_any_schema,
                           NOT (r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR
                                r.rolreplication OR r.rolbypassrls) AS restricted_role,
                           NOT EXISTS (
                               SELECT 1 FROM pg_roles inherited
                               WHERE inherited.oid <> r.oid
                                 AND inherited.rolname <> 'pg_database_owner'
                                 AND pg_has_role(r.oid, inherited.oid, 'MEMBER')
                           ) AS no_role_memberships
                    FROM pg_roles r
                    LEFT JOIN pg_namespace n ON n.nspname = 'rosterdesk'
                    WHERE r.rolname = current_user
                """),
                    {"database": expected_database, "role": expected_user, "other": other_database},
                )
                .mappings()
                .one()
            )
            result.update(
                server_version_num=row["version_number"],
                supported_version=row["version_number"] >= 170000,
                database_matches=row["database_matches"],
                role_matches=row["role_matches"],
                schema_available=row["schema_usage"] is True,
                schema_privileges=(
                    row["schema_create"] is False and row["owns_schema"] is False
                    if purpose == "runtime"
                    else row["schema_create"] is True and row["owns_schema"] is True
                ),
                runtime_ownership_restricted=(
                    not row["owns_any_database"] and not row["owns_any_schema"]
                    if purpose == "runtime"
                    else True
                ),
                restricted_role=row["restricted_role"],
                no_unexpected_memberships=row["no_role_memberships"],
                cross_connect_grant_denied=not row["cross_grant"],
            )
    except SQLAlchemyError:
        result["verification_error"] = "Connection or catalog verification failed"
        return result
    finally:
        engine.dispose()

    if not result["database_matches"] or not result["role_matches"]:
        return result
    # Only the other RosterDesk database is probed, with the same non-admin identity.
    # A successful connection is immediately closed without executing any SQL.
    try:
        with psycopg.connect(
            host=url.host,
            hostaddr=LOCAL_ADDRESSES[url.host],
            port=5432,
            dbname=other_database,
            user=expected_user,
            password=url.password,
            connect_timeout=5,
            sslmode="prefer",
            options="-c statement_timeout=5000",
        ):
            result["cross_connection_denied"] = False
    except psycopg.OperationalError as exc:
        # An arbitrary network error is insufficient evidence of authorization denial.
        message = str(exc).lower()
        denial = (
            exc.sqlstate in {"42501", "28000"}
            or "permission denied for database" in message
            or "pg_hba.conf rejects connection" in message
            or "no pg_hba.conf entry" in message
        )
        result["cross_connection_denied"] = denial
        if not denial:
            result["cross_verification_error"] = "Connection failure could not establish denial"
    return result


def verification_passed(result: dict[str, bool | int | str]) -> bool:
    required = (
        "connected",
        "supported_version",
        "database_matches",
        "role_matches",
        "schema_available",
        "schema_privileges",
        "runtime_ownership_restricted",
        "restricted_role",
        "no_unexpected_memberships",
        "cross_connect_grant_denied",
        "cross_connection_denied",
    )
    return all(result.get(key) is True for key in required)
