"""G2-F seed checks, confined to rollback-only ephemeral testing workspaces."""

import os
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.database import create_migration_engine
from app.core.database_verification import local_verification_settings
from app.core.migration_guard import preflight
from app.seed_data import FIXTURE_KINDS, build_fixture
from app.seed_provisioning import (
    FixtureConflictError,
    provision_fixture,
    provision_in_transaction,
    table,
    verify_existing,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("ROSTERDESK_RUN_G2F_INTEGRATION") != "1",
        reason="Local testing seed checks require explicit G2-F opt-in",
    ),
]


@pytest.fixture(scope="module")
def testing_settings():
    path = os.environ.get("ROSTERDESK_INTEGRATION_ENV_FILE")
    try:
        return local_verification_settings("testing", Path(path) if path else None)
    except Exception:
        pytest.fail("Testing configuration unavailable; check locally", pytrace=False)


@pytest.fixture
def engine(testing_settings):
    result = create_migration_engine(testing_settings)
    try:
        # Refuse any unexpected schema/identity before creating temporary rows.
        with result.begin() as connection:
            preflight(connection, "testing", "check")
        yield result
    except (SQLAlchemyError, ValueError):
        pytest.fail("Local testing schema or identity verification failed", pytrace=False)
    finally:
        result.dispose()


@pytest.mark.parametrize("kind", FIXTURE_KINDS)
def test_live_seed_reproducibility_idempotency_and_isolation(engine, kind):
    fixture = build_fixture(kind, namespace=uuid4())
    other = build_fixture(kind, namespace=uuid4())
    with engine.connect() as connection:
        tx = connection.begin()
        try:
            assert provision_in_transaction(connection, "testing", other) == "created"
            assert provision_in_transaction(connection, "testing", fixture) == "created"
            verify_existing(connection, fixture)
            assert provision_in_transaction(connection, "testing", fixture) == "unchanged"
            verify_existing(connection, other)
            employee = table("employees")
            target = fixture.rows["employees"][0]["id"]
            connection.execute(
                employee.update()
                .where(employee.c.workspace_id == fixture.workspace_id, employee.c.id == target)
                .values(capacity=99)
            )
            with pytest.raises(FixtureConflictError, match="employees"):
                provision_in_transaction(connection, "testing", fixture)
            assert (
                connection.execute(
                    select(employee.c.capacity).where(employee.c.id == target)
                ).scalar_one()
                == 99
            )
            verify_existing(connection, other)
        finally:
            tx.rollback()
    with engine.connect() as connection:
        workspace = table("workspaces")
        assert (
            connection.execute(
                select(workspace.c.id).where(
                    workspace.c.id.in_([fixture.workspace_id, other.workspace_id])
                )
            ).first()
            is None
        )


def test_live_failed_seed_rolls_back_entire_transaction(engine, testing_settings):
    fixture = build_fixture("intentionally-incomplete", namespace=uuid4())
    rows = deepcopy(fixture.rows)
    # Failure after workspace and pods have already been inserted must roll them back.
    rows["employees"][0]["capacity"] = 101
    broken = replace(fixture, rows=rows)
    with pytest.raises(IntegrityError) as failure:
        provision_fixture(testing_settings, "testing", "rosterdesk_test", broken)
    assert failure.value.orig.sqlstate == "23514"
    with engine.connect() as connection:
        workspace = table("workspaces")
        assert (
            connection.execute(
                select(workspace.c.id).where(workspace.c.id == fixture.workspace_id)
            ).first()
            is None
        )


@pytest.mark.parametrize("kind", FIXTURE_KINDS)
def test_g3_full_fixture_draft_persistence(engine, kind):
    from app.scheduling.optimizer import solve
    from app.scheduling.persistence import load_locked, persist_locked, roster_allocations
    from app.scheduling.snapshot import snapshot_from_rows
    from app.seed_data import MONTH_START

    fixture = build_fixture(kind, namespace=uuid4())
    prepared = snapshot_from_rows(fixture.workspace_id, MONTH_START, fixture.rows)
    result = solve(prepared)
    assert result.allocations is not None and result.validation.hard_valid
    assert result.validation.publishable == (kind == "intended-feasible")
    actor = uuid4()
    with engine.connect() as connection:
        tx = connection.begin()
        try:
            assert provision_in_transaction(connection, "testing", fixture) == "created"
            connection.execute(
                table("memberships").insert(),
                dict(
                    id=actor,
                    workspace_id=fixture.workspace_id,
                    auth_user_id=uuid4(),
                    role="ops_manager",
                    active=True,
                ),
            )
            snapshot = load_locked(connection, fixture.workspace_id, actor, MONTH_START)
            roster_id = persist_locked(connection, snapshot, result, actor)
            actual = roster_allocations(connection, fixture.workspace_id, roster_id)
            assert set(actual) == set(result.allocations)
            entries = table("roster_entries")
            assert (
                len(
                    connection.execute(
                        select(entries.c.id).where(
                            entries.c.workspace_id == fixture.workspace_id,
                            entries.c.roster_id == roster_id,
                        )
                    ).all()
                )
                == 992
            )
            conflicts = table("conflicts")
            critical = connection.execute(
                select(conflicts.c.id).where(
                    conflicts.c.workspace_id == fixture.workspace_id,
                    conflicts.c.roster_id == roster_id,
                    conflicts.c.severity == "critical",
                )
            ).all()
            assert bool(critical) == (kind == "intentionally-incomplete")
        finally:
            tx.rollback()
    with engine.connect() as connection:
        assert (
            connection.execute(
                select(table("workspaces").c.id).where(
                    table("workspaces").c.id == fixture.workspace_id
                )
            ).first()
            is None
        )


def test_g46_fixture_api_scenarios_and_role_isolation(engine):
    from contextlib import contextmanager
    from datetime import date

    from fastapi.testclient import TestClient

    from app.core.auth import AuthenticationError
    from app.main import create_app

    fixture = build_fixture("intentionally-incomplete", namespace=uuid4())
    workspace = fixture.workspace_id
    employees = {r["code"]: r for r in fixture.rows["employees"]}
    brands = {r["name"][:3]: r["id"] for r in fixture.rows["brands"]}
    processes = {r["code"]: r["id"] for r in fixture.rows["processes"]}
    bps = {(r["brand_id"], r["process_id"]): r["id"] for r in fixture.rows["brand_processes"]}
    target = str(bps[brands["B03"], processes["NDR"]])
    subject = {role: uuid4() for role in ("ops_manager", "pod_lead", "employee")}
    headers = {role: {"Authorization": "Bearer " + role} for role in subject}
    path = f"/api/v1/workspaces/{workspace}"

    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            assert provision_in_transaction(connection, "testing", fixture) == "created"
            for role in subject:
                employee_id = (
                    None
                    if role == "ops_manager"
                    else employees["E01" if role == "pod_lead" else "E02"]["id"]
                )
                connection.execute(
                    table("memberships").insert(),
                    dict(
                        id=uuid4(),
                        workspace_id=workspace,
                        auth_user_id=subject[role],
                        role=role,
                        employee_id=employee_id,
                        active=True,
                    ),
                )

            class TransactionEngine:
                @contextmanager
                def connect(self):
                    yield connection

                @contextmanager
                def begin(self):
                    with connection.begin_nested():
                        yield connection

            class Verifier:
                def verify(self, authorization):
                    role = authorization.removeprefix("Bearer ") if authorization else ""
                    if role not in subject:
                        raise AuthenticationError("Invalid credentials")
                    return subject[role]

            with TestClient(create_app(engine=TransactionEngine(), verifier=Verifier())) as client:
                manager, lead, employee = (
                    headers[r] for r in ("ops_manager", "pod_lead", "employee")
                )
                assert len(client.get(path + "/employees", headers=manager).json()) == 32
                assert len(client.get(path + "/employees", headers=lead).json()) == 8
                assert len(client.get(path + "/employees", headers=employee).json()) == 1
                outside = employees["E09"]
                update = {
                    k: outside[k]
                    for k in (
                        "name",
                        "code",
                        "pod_id",
                        "capacity",
                        "max_weekly_days",
                        "holiday_work_allowed",
                        "comp_off_eligible",
                        "active",
                    )
                }
                update["pod_id"] = str(update["pod_id"])
                update["capacity"] = 50
                denied = client.put(
                    path + "/employees/" + str(outside["id"]) + "?expected_version=1",
                    headers=lead,
                    json=update,
                )
                assert denied.status_code == 404
                assert (
                    client.put(
                        path + "/employees/" + str(outside["id"]) + "?expected_version=1",
                        headers=employee,
                        json=update,
                    ).status_code
                    == 403
                )
                assert (
                    client.post(
                        path + "/rosters/generate", headers=employee, json={"month": "2026-12-01"}
                    ).status_code
                    == 403
                )
                generated = client.post(
                    path + "/rosters/generate", headers=manager, json={"month": "2026-12-01"}
                )
                assert generated.status_code == 200, generated.text
                assert not generated.json()["publishable"]
                roster_id = generated.json()["roster_id"]
                url = path + "/rosters/" + roster_id
                view = client.get(url, headers=manager).json()
                assert len(view["entries"]) == 992
                lead_view = client.get(url, headers=lead).json()
                assert len(lead_view["entries"]) == 248
                assert client.get(url, headers=employee).status_code == 404
                assert (
                    client.post(
                        url + "/publish", headers=employee, json={"expected_version": 1}
                    ).status_code
                    == 403
                )
                assert (
                    client.post(
                        url + "/publish", headers=manager, json={"expected_version": 1}
                    ).status_code
                    == 409
                )
                b13 = str(bps[brands["B13"], processes["CS"]])
                assert any(
                    c["brand_process_id"] == b13
                    and c["date"] == "2026-12-16"
                    and c["type"] == "capacity_shortage"
                    for c in view["conflicts"]
                )
                assert not any(
                    c["brand_process_id"] == b13
                    and c["date"] == "2026-12-15"
                    and c["type"] == "capacity_shortage"
                    for c in view["conflicts"]
                )
                entry = next(
                    e
                    for e in view["entries"]
                    if e["employee_id"] == str(employees["E02"]["id"]) and e["date"] == "2026-12-10"
                )
                allocation = [a for a in view["allocations"] if a["roster_entry_id"] == entry["id"]]
                missing = next(a for a in allocation if a["brand_process_id"] == target)
                edit = client.post(
                    url + "/edit",
                    headers=manager,
                    json={
                        "employee_id": entry["employee_id"],
                        "date": entry["date"],
                        "expected_version": 1,
                        "allocations": [
                            {
                                "brand_process_id": a["brand_process_id"],
                                "shift_id": a["shift_id"],
                                "capacity_points": a["capacity_points"],
                            }
                            for a in allocation
                            if a["brand_process_id"] != target
                        ],
                    },
                )
                assert edit.status_code == 200, edit.text
                backups = client.post(
                    url + "/backups",
                    headers=manager,
                    json={
                        "brand_process_id": target,
                        "date": "2026-12-10",
                        "shift_id": missing["shift_id"],
                    },
                )
                assert backups.status_code == 200, backups.text
                assert any(
                    c["allocation"]["employee_id"] == entry["employee_id"]
                    and c["allocation"]["points"] >= 30
                    for c in backups.json()
                )
                # Change a previously scheduled day through the real leave endpoints.
                e01 = employees["E01"]["id"]
                working = next(
                    e
                    for e in view["entries"]
                    if e["employee_id"] == str(e01) and e["work_status"] == "work"
                )
                day = date.fromisoformat(working["date"]).isoformat()
                leave = client.post(
                    path + "/leave_requests",
                    headers=manager,
                    json={
                        "employee_id": str(e01),
                        "start_date": day,
                        "end_date": day,
                        "type": "leave",
                    },
                )
                assert leave.status_code == 200, leave.text
                record = leave.json()["resource"]
                approved = client.post(
                    path + "/leave_requests/" + record["id"] + "/decision",
                    headers=manager,
                    json={"expected_version": record["version"], "status": "approved"},
                )
                assert approved.status_code == 200, approved.text
                checked = client.get(url + "/validate", headers=manager)
                assert (
                    checked.status_code == 200
                    and checked.json()["stale"]
                    and not checked.json()["hard_valid"]
                )
                regenerated = client.post(
                    path + "/rosters/generate",
                    headers=manager,
                    json={"month": "2026-12-01", "baseline_id": roster_id},
                )
                assert regenerated.status_code == 200, regenerated.text
                assert not regenerated.json()["publishable"]
        finally:
            transaction.rollback()


def test_g7_expired_reviewer_workspace_access(engine):
    from datetime import UTC, datetime, timedelta

    from scripts.provision_production_reviewer import reviewer_fixture

    from app.core.authorization import AccessDenied, active_workspaces, resolve_principal

    subject = uuid4()
    now = datetime.now(UTC)
    active = reviewer_fixture("intended-feasible", subject, 24, now)
    expired = reviewer_fixture("intentionally-incomplete", subject, 1, now - timedelta(hours=2))
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            assert provision_in_transaction(connection, "testing", active) == "created"
            assert provision_in_transaction(connection, "testing", expired) == "created"
            assert {r["id"] for r in active_workspaces(connection, subject)} == {
                active.workspace_id
            }
            assert resolve_principal(connection, subject, active.workspace_id).role == "ops_manager"
            from scripts.apply_production_migration import check_drift
            from scripts.link_production_role import link_role

            check_drift(connection)
            lead, employee = uuid4(), uuid4()
            assert (
                link_role(connection, active.workspace_id, subject, lead, "E01", "pod_lead")
                == "linked"
            )
            assert (
                link_role(connection, active.workspace_id, subject, lead, "E01", "pod_lead")
                == "unchanged"
            )
            assert (
                link_role(connection, active.workspace_id, subject, employee, "E02", "employee")
                == "linked"
            )
            assert resolve_principal(connection, lead, active.workspace_id).role == "pod_lead"
            assert resolve_principal(connection, employee, active.workspace_id).role == "employee"
            with pytest.raises(ValueError):
                link_role(connection, active.workspace_id, subject, uuid4(), "E02", "pod_lead")
            with pytest.raises(ValueError):
                link_role(connection, expired.workspace_id, subject, uuid4(), "E01", "pod_lead")
            with pytest.raises(AccessDenied):
                resolve_principal(connection, subject, expired.workspace_id)
        finally:
            transaction.rollback()
