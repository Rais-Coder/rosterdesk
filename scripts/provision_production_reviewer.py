"""Prepare an expiring isolated fictional reviewer workspace after deployment approval."""

import argparse
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID, uuid5

from sqlalchemy import func, select, text

from backend.app.core.config import Settings
from backend.app.core.database import create_migration_engine, database_target
from backend.app.core.migration_guard import INITIAL_REVISION
from backend.app.seed_data import FIXTURE_KINDS, SEED_NAMESPACE, build_fixture
from backend.app.seed_provisioning import insert_new_fixture, table


def validate_project(settings: Settings, project_ref: str):
    if (
        settings.app_env != "production"
        or settings.supabase_url != f"https://{project_ref}.supabase.co"
    ):
        raise ValueError("Explicit matching Supabase production project required")
    if not project_ref.isalnum():
        raise ValueError("Invalid project reference")
    for purpose, role in (
        ("runtime", "rosterdesk_app"),
        ("migration", "rosterdesk_migrator"),
    ):
        url = database_target(settings, purpose)
        host = url.host or ""
        direct = host == f"db.{project_ref}.supabase.co" and url.username == role
        pooled = (
            host.endswith(".pooler.supabase.com")
            and url.username == f"{role}.{project_ref}"
        )
        if (
            url.database != "postgres"
            or url.port not in (None, 5432)
            or not (direct or pooled)
        ):
            raise ValueError(
                "Database target does not match the approved project/session role"
            )
    if urlsplit(settings.supabase_url).scheme != "https":
        raise ValueError("HTTPS identity target required")


def reviewer_fixture(
    kind, subject: UUID, hours: int, now: datetime, *, namespace: UUID | None = None
):
    namespace = namespace or uuid5(SEED_NAMESPACE, f"reviewer/{subject}/{kind}")
    fixture = build_fixture(kind, namespace=namespace)
    fixture.rows["workspaces"][0].update(
        is_demo=True, expires_at=now + timedelta(hours=hours)
    )
    membership_id = uuid5(namespace, "active-reviewer")
    fixture.rows["memberships"].append(
        {
            "id": membership_id,
            "workspace_id": fixture.workspace_id,
            "auth_user_id": subject,
            "role": "ops_manager",
            "employee_id": None,
            "active": True,
            "version": 1,
        }
    )
    fixture.rows["audit_logs"].append(
        {
            "id": uuid5(namespace, "reviewer-audit"),
            "workspace_id": fixture.workspace_id,
            "action": "provision_reviewer",
            "entity_type": "workspace",
            "entity_id": fixture.workspace_id,
            "request_id": uuid5(namespace, "reviewer-request"),
            "actor_id": None,
            "before": None,
            "after": {
                "fixture": kind,
                "expires_at": fixture.rows["workspaces"][0]["expires_at"].isoformat(),
            },
        }
    )
    return fixture


def preflight_production(connection):
    connection.execute(text("SELECT pg_advisory_xact_lock(20261218, 1)"))
    valid = connection.execute(
        text("""
        SELECT current_database()='postgres'
          AND current_setting('server_version_num')::integer >= 170000
          AND current_user='rosterdesk_migrator' AND session_user='rosterdesk_migrator'
          AND EXISTS (
            SELECT 1 FROM pg_namespace n JOIN pg_roles r ON r.oid=n.nspowner
            WHERE n.nspname='rosterdesk' AND r.rolname=current_user
              AND NOT (r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication OR r.rolbypassrls)
          )
          AND EXISTS (
            SELECT 1 FROM pg_roles r WHERE r.rolname='rosterdesk_app' AND r.rolcanlogin
              AND NOT (r.rolsuper OR r.rolcreaterole OR r.rolcreatedb
                       OR r.rolreplication OR r.rolbypassrls)
              AND NOT EXISTS (SELECT 1 FROM pg_auth_members a WHERE a.member=r.oid)
          )
          AND has_schema_privilege('rosterdesk_app','rosterdesk','USAGE')
          AND NOT has_schema_privilege('rosterdesk_app','rosterdesk','CREATE')
          AND NOT has_schema_privilege('anon','rosterdesk','USAGE')
          AND NOT has_schema_privilege('authenticated','rosterdesk','USAGE')
          AND NOT has_schema_privilege('service_role','rosterdesk','USAGE')
    """)
    ).scalar_one()
    revision = (
        connection.execute(text("SELECT version_num FROM rosterdesk.alembic_version"))
        .scalars()
        .all()
    )
    if not valid or revision != [INITIAL_REVISION]:
        raise ValueError("Production migration identity or revision invalid")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-ref", required=True)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--auth-user-id", type=UUID, required=True)
    parser.add_argument("--fixture", choices=FIXTURE_KINDS, required=True)
    parser.add_argument("--ttl-hours", type=int, default=24, choices=range(1, 169))
    parser.add_argument("--confirm-production", action="store_true", required=True)
    args = parser.parse_args()
    engine = None
    try:
        settings = Settings(_env_file=args.env_file)
        validate_project(settings, args.project_ref)
        now = datetime.now(UTC)
        fixture = reviewer_fixture(args.fixture, args.auth_user_id, args.ttl_hours, now)
        engine = create_migration_engine(settings)
        with engine.begin() as connection:
            preflight_production(connection)
            w, m = table("workspaces"), table("memberships")
            existing = (
                connection.execute(
                    select(w).where(w.c.id == fixture.workspace_id).with_for_update()
                )
                .mappings()
                .one_or_none()
            )
            if existing:
                member = connection.execute(
                    select(m.c.id).where(
                        m.c.workspace_id == fixture.workspace_id,
                        m.c.auth_user_id == args.auth_user_id,
                        m.c.active.is_(True),
                        m.c.role == "ops_manager",
                    )
                ).first()
                if (
                    existing["is_demo"]
                    and existing["active"]
                    and existing["expires_at"] > now
                    and member
                ):
                    print("Existing reviewer workspace unchanged.")
                    return 0
                raise ValueError("Existing reviewer workspace differs or expired")
            count = connection.execute(
                select(func.count())
                .select_from(w)
                .where(
                    w.c.is_demo.is_(True), w.c.active.is_(True), w.c.expires_at > now
                )
            ).scalar_one()
            if count >= 10:
                raise ValueError("Active demo workspace limit reached")
            insert_new_fixture(connection, fixture)
        print(
            "Production reviewer workspace created; expiry enforced by API membership checks."
        )
        return 0
    except Exception:
        print(
            "Production reviewer provisioning blocked or failed. Review project and identity privately."
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
