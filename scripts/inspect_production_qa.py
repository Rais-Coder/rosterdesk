"""Read-only diagnostic of the three private QA Auth subjects and prior bootstrap state."""

import getpass
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import func, select, text

from backend.app.core.config import Settings
from backend.app.core.database import create_migration_engine
from backend.app.seed_provisioning import table
from scripts.production_qa import (
    QARejected,
    qa_membership_counts,
    safe_diagnostic,
    validate_qa_subjects,
)
from scripts.provision_production_reviewer import (
    preflight_production,
    reviewer_fixture,
    validate_project,
)


def main():
    if not sys.stdin.isatty():
        print("BLOCKED: private interactive terminal required")
        return 1
    engine = None
    stage = "private subject entry"
    try:
        subjects = {
            role: UUID(getpass.getpass(f"Existing QA {role} Auth user UUID: "))
            for role in ("ops_manager", "pod_lead", "employee")
        }
        if len(set(subjects.values())) != 3:
            print("FAIL distinct QA account guard: duplicate Auth subjects")
            return 1
        stage = "production configuration"
        settings = Settings(_env_file=Path(r"D:\RosterDesk-Private\.env.production"))
        validate_project(settings, "byuqoavvvkbyoeuwzrnn")
        engine = create_migration_engine(settings)
        with engine.begin() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            stage = "production migration identity"
            preflight_production(connection)
            print("PASS production migration identity and revision")
            stage = "QA membership guard"
            counts = qa_membership_counts(connection, subjects)
            for role, count in counts.items():
                print(f"{role} existing memberships: {count}")
            w, m, a = (
                table(name) for name in ("workspaces", "memberships", "audit_logs")
            )
            now = datetime.now(UTC)
            stage = "workspace cap and prior QA footprint"
            active = connection.execute(
                select(func.count())
                .select_from(w)
                .where(
                    w.c.is_demo.is_(True), w.c.active.is_(True), w.c.expires_at > now
                )
            ).scalar_one()
            print(f"Active demo workspace count: {active}")
            for kind in ("intended-feasible", "intentionally-incomplete"):
                fixture = reviewer_fixture(kind, subjects["ops_manager"], 2, now)
                found = connection.execute(
                    select(func.count())
                    .select_from(w)
                    .where(w.c.id == fixture.workspace_id)
                ).scalar_one()
                memberships = connection.execute(
                    select(func.count())
                    .select_from(m)
                    .where(m.c.workspace_id == fixture.workspace_id)
                ).scalar_one()
                print(
                    f"{kind} legacy reviewer-namespace matches: {found}; memberships: {memberships}"
                )
                if found:
                    meta = (
                        connection.execute(
                            select(
                                w.c.active,
                                (w.c.expires_at > func.now()).label("unexpired"),
                                func.round(
                                    func.extract(
                                        "epoch", w.c.expires_at - w.c.created_at
                                    )
                                    / 3600
                                ).label("ttl_hours"),
                            ).where(w.c.id == fixture.workspace_id)
                        )
                        .mappings()
                        .one()
                    )
                    reviewer_events = connection.execute(
                        select(func.count())
                        .select_from(a)
                        .where(
                            a.c.workspace_id == fixture.workspace_id,
                            a.c.entity_id == fixture.workspace_id,
                            a.c.action == "provision_reviewer",
                        )
                    ).scalar_one()
                    linked_roles = {
                        role: connection.execute(
                            select(func.count())
                            .select_from(m)
                            .where(
                                m.c.workspace_id == fixture.workspace_id,
                                m.c.auth_user_id == subject,
                                m.c.role == role,
                                m.c.active.is_(True),
                            )
                        ).scalar_one()
                        for role, subject in subjects.items()
                    }
                    print(
                        f"  active={meta['active']}; unexpired={meta['unexpired']}; TTL hours={meta['ttl_hours']}; reviewer provisioning events={reviewer_events}; matching active roles={linked_roles}"
                    )
            try:
                validate_qa_subjects(connection, subjects)
            except QARejected as error:
                print(
                    "FAIL", safe_diagnostic("existing account membership guard", error)
                )
                return 1
            if active > 8:
                print("FAIL active workspace cap guard")
                return 1
            print(
                "PASS three distinct QA-isolated subjects and sufficient cap; safe for a new isolated QA bootstrap"
            )
            return 0
    except Exception as error:
        print("FAIL", safe_diagnostic(stage, error))
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
