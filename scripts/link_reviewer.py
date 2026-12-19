"""Link a pre-created Supabase user to a local fictional RosterDesk workspace."""

import argparse
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import select

from backend.app.core.database import create_migration_engine
from backend.app.core.database_verification import local_verification_settings
from backend.app.core.migration_guard import preflight
from backend.app.seed_data import FIXTURE_KINDS, build_fixture
from backend.app.seed_provisioning import table


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", choices=FIXTURE_KINDS, required=True)
    parser.add_argument("--auth-user-id", type=UUID, required=True)
    parser.add_argument(
        "--role", choices=("ops_manager", "pod_lead", "employee"), default="ops_manager"
    )
    parser.add_argument("--employee-code")
    parser.add_argument("--env-file", type=Path, required=True)
    args = parser.parse_args()
    engine = None
    try:
        settings = local_verification_settings("development", args.env_file)
        fixture = build_fixture(args.fixture)
        engine = create_migration_engine(settings)
        with engine.begin() as connection:
            preflight(connection, "development", "check")
            w, m, e, p = (
                table(n) for n in ("workspaces", "memberships", "employees", "pods")
            )
            workspace = (
                connection.execute(
                    select(w)
                    .where(w.c.id == fixture.workspace_id, w.c.active.is_(True))
                    .with_for_update()
                )
                .mappings()
                .one_or_none()
            )
            if (
                workspace is None
                or workspace["name"] != fixture.rows["workspaces"][0]["name"]
            ):
                raise ValueError("Expected fictional workspace unavailable")
            employee_id = None
            if args.role != "ops_manager":
                employee = (
                    connection.execute(
                        select(e).where(
                            e.c.workspace_id == fixture.workspace_id,
                            e.c.code == args.employee_code,
                            e.c.active.is_(True),
                        )
                    )
                    .mappings()
                    .one_or_none()
                )
                if not employee:
                    raise ValueError("Active fictional employee required")
                employee_id = employee["id"]
                if (
                    args.role == "pod_lead"
                    and not connection.execute(
                        select(p.c.id).where(
                            p.c.workspace_id == fixture.workspace_id,
                            p.c.id == employee["pod_id"],
                            p.c.lead_employee_id == employee_id,
                            p.c.active.is_(True),
                        )
                    ).first()
                ):
                    raise ValueError("Employee is not the assigned pod lead")
            existing = (
                connection.execute(
                    select(m).where(
                        m.c.workspace_id == fixture.workspace_id,
                        m.c.auth_user_id == args.auth_user_id,
                    )
                )
                .mappings()
                .one_or_none()
            )
            if existing:
                if (
                    not existing["active"]
                    or existing["role"] != args.role
                    or existing["employee_id"] != employee_id
                ):
                    raise ValueError(
                        "Existing membership differs; no role modification performed"
                    )
                print("Existing matching membership unchanged.")
                return 0
            member_id = uuid4()
            connection.execute(
                m.insert(),
                dict(
                    id=member_id,
                    workspace_id=fixture.workspace_id,
                    auth_user_id=args.auth_user_id,
                    role=args.role,
                    employee_id=employee_id,
                    active=True,
                ),
            )
            connection.execute(
                table("audit_logs").insert(),
                dict(
                    id=uuid4(),
                    workspace_id=fixture.workspace_id,
                    action="link_reviewer",
                    entity_type="membership",
                    entity_id=member_id,
                    request_id=uuid4(),
                    after={"role": args.role, "fixture": args.fixture},
                ),
            )
        print("Local fictional workspace membership linked.")
        return 0
    except Exception:
        print(
            "Link failed safely. Check local target, existing membership, fixture and user ID privately."
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
