"""Link a separately created Auth subject to a scoped role in an existing reviewer demo."""

import argparse
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import func, select

from backend.app.core.config import Settings
from backend.app.core.database import create_migration_engine
from backend.app.seed_data import FIXTURE_KINDS
from backend.app.seed_provisioning import table
from scripts.provision_production_reviewer import (
    preflight_production,
    reviewer_fixture,
    validate_project,
)


def link_role(connection, workspace_id, manager_subject, subject, employee_code, role):
    if role not in {"pod_lead", "employee"} or manager_subject == subject:
        raise ValueError("A distinct reviewer subject and scoped role are required")
    w, m, e, p = (table(n) for n in ("workspaces", "memberships", "employees", "pods"))
    workspace = connection.execute(
        select(w.c.id)
        .where(
            w.c.id == workspace_id,
            w.c.is_demo.is_(True),
            w.c.active.is_(True),
            w.c.expires_at > func.now(),
        )
        .with_for_update()
    ).scalar_one_or_none()
    manager = connection.execute(
        select(m.c.id).where(
            m.c.workspace_id == workspace_id,
            m.c.auth_user_id == manager_subject,
            m.c.role == "ops_manager",
            m.c.active.is_(True),
        )
    ).scalar_one_or_none()
    if workspace is None or manager is None:
        raise ValueError("Active isolated reviewer workspace required")
    employee = (
        connection.execute(
            select(e).where(
                e.c.workspace_id == workspace_id,
                e.c.code == employee_code,
                e.c.active.is_(True),
            )
        )
        .mappings()
        .one_or_none()
    )
    if employee is None:
        raise ValueError("Active fictional employee required")
    if (
        role == "pod_lead"
        and connection.execute(
            select(p.c.id).where(
                p.c.workspace_id == workspace_id,
                p.c.id == employee["pod_id"],
                p.c.lead_employee_id == employee["id"],
                p.c.active.is_(True),
            )
        ).scalar_one_or_none()
        is None
    ):
        raise ValueError("Employee is not the assigned pod lead")
    existing = (
        connection.execute(
            select(m).where(
                m.c.workspace_id == workspace_id, m.c.auth_user_id == subject
            )
        )
        .mappings()
        .one_or_none()
    )
    if existing:
        if (
            existing["active"]
            and existing["role"] == role
            and existing["employee_id"] == employee["id"]
        ):
            return "unchanged"
        raise ValueError("Existing membership differs; no role changes performed")
    identity = uuid4()
    connection.execute(
        m.insert(),
        dict(
            id=identity,
            workspace_id=workspace_id,
            auth_user_id=subject,
            role=role,
            employee_id=employee["id"],
            active=True,
        ),
    )
    connection.execute(
        table("audit_logs").insert(),
        dict(
            id=uuid4(),
            workspace_id=workspace_id,
            action="link_demo_role",
            entity_type="membership",
            entity_id=identity,
            request_id=uuid4(),
            after={"role": role, "employee_code": employee_code},
        ),
    )
    return "linked"


def main():
    from datetime import UTC, datetime

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-ref", required=True)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--manager-subject", type=UUID, required=True)
    parser.add_argument("--auth-user-id", type=UUID, required=True)
    parser.add_argument("--fixture", choices=FIXTURE_KINDS, required=True)
    parser.add_argument("--role", choices=("pod_lead", "employee"), required=True)
    parser.add_argument("--employee-code", required=True)
    parser.add_argument("--confirm-production", action="store_true", required=True)
    args = parser.parse_args()
    engine = None
    try:
        settings = Settings(_env_file=args.env_file)
        validate_project(settings, args.project_ref)
        fixture = reviewer_fixture(
            args.fixture, args.manager_subject, 24, datetime.now(UTC)
        )
        engine = create_migration_engine(settings)
        with engine.begin() as connection:
            preflight_production(connection)
            result = link_role(
                connection,
                fixture.workspace_id,
                args.manager_subject,
                args.auth_user_id,
                args.employee_code,
                args.role,
            )
        print(f"Scoped fictional reviewer membership {result}.")
        return 0
    except Exception:
        print(
            "Reviewer role linking blocked or failed. Check the approved project and subjects privately."
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
