"""Private operator-run QA acceptance with dedicated new Auth accounts and scoped teardown."""

import getpass
import re
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4, uuid5

from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from backend.app.core.config import Settings
from backend.app.core.database import (
    create_migration_engine,
    create_runtime_engine,
    verify_production_runtime,
)
from backend.app.seed_data import SEED_NAMESPACE
from backend.app.seed_provisioning import (
    FixtureConflictError,
    insert_new_fixture,
    table,
)
from scripts.link_production_role import link_role
from scripts.production_acceptance import BACKEND, PROJECT
from scripts.provision_production_reviewer import (
    preflight_production,
    reviewer_fixture,
    validate_project,
)


class QARejected(ValueError):
    """A fixed, safe failure reason from the QA guards."""


SAFE_REASONS = {
    "Distinct QA accounts required",
    "Dedicated QA sign-in failed",
    "QA account has existing membership; refuse reviewer or reused account",
    "Active workspace cap would be exceeded",
    "Production migration identity or revision invalid",
    "Active isolated reviewer workspace required",
    "Active fictional employee required",
    "Employee is not the assigned pod lead",
    "Existing membership differs; no role changes performed",
    "A distinct reviewer subject and scoped role are required",
    "Fictional workspace name already exists with another identity",
    "QA assertion failed",
    "QA workspace cleanup mismatch",
    "QA workspace identity or name collision",
}


def safe_diagnostic(stage, error):
    """Never include a raw exception, statement, params, response body or identifiers."""
    detail = f"stage={stage}; category={type(error).__name__}"
    if type(error) in (ValueError, QARejected, FixtureConflictError):
        message = str(error)
        if message in SAFE_REASONS:
            return f"{detail}; reason={message}"
        if isinstance(error, FixtureConflictError) and re.fullmatch(
            r"Existing fictional fixture differs in [a-z_]+", message
        ):
            return f"{detail}; reason={message}"
    if isinstance(error, DBAPIError):
        sqlstate = getattr(error.orig, "sqlstate", None)
        if isinstance(sqlstate, str) and re.fullmatch(r"[0-9A-Z]{5}", sqlstate):
            detail += f"; SQLSTATE={sqlstate}"
        diag = getattr(error.orig, "diag", None)
        for name in ("table_name", "constraint_name"):
            value = getattr(diag, name, None)
            if isinstance(value, str) and re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", value):
                detail += f"; {name}={value}"
    return detail


def qa_membership_counts(connection, subjects):
    """Return counts per requested account without emitting subject identifiers."""
    m = table("memberships")
    return {
        role: connection.execute(
            select(func.count()).select_from(m).where(m.c.auth_user_id == subject)
        ).scalar_one()
        for role, subject in subjects.items()
    }


def qa_fixture(kind, subject, run_id, now):
    namespace = uuid5(SEED_NAMESPACE, f"qa/{run_id}/{subject}/{kind}")
    fixture = reviewer_fixture(kind, subject, 2, now, namespace=namespace)
    fixture.rows["workspaces"][0]["name"] = f"RosterDesk QA {kind} {namespace.hex[:12]}"
    event = next(
        row
        for row in fixture.rows["audit_logs"]
        if row["action"] == "provision_reviewer"
    )
    event["action"] = "qa_provision"
    event["after"].update(purpose="acceptance_qa", run_id=str(run_id))
    return fixture


def qa_provenance(connection, workspace_id, subject, run_id):
    """Require the run-specific owner and explicit QA bootstrap event; no reviewer reuse."""
    w, m, a = (table(name) for name in ("workspaces", "memberships", "audit_logs"))
    owner = connection.execute(
        select(m.c.id).where(
            m.c.workspace_id == workspace_id,
            m.c.auth_user_id == subject,
            m.c.role == "ops_manager",
            m.c.active.is_(True),
        )
    ).first()
    marker = connection.execute(
        select(a.c.id).where(
            a.c.workspace_id == workspace_id,
            a.c.entity_id == workspace_id,
            a.c.entity_type == "workspace",
            a.c.action == "qa_provision",
            a.c.actor_id.is_(None),
            a.c.after["purpose"].astext == "acceptance_qa",
            a.c.after["run_id"].astext == str(run_id),
        )
    ).first()
    workspace = connection.execute(
        select(w.c.id).where(
            w.c.id == workspace_id,
            w.c.is_demo.is_(True),
            w.c.name.like("RosterDesk QA %"),
            ~select(a.c.id)
            .where(a.c.workspace_id == w.c.id, a.c.action == "provision_reviewer")
            .exists(),
        )
    ).first()
    return bool(owner and marker and workspace)


def validate_qa_subjects(connection, subjects):
    if (
        set(subjects) != {"ops_manager", "pod_lead", "employee"}
        or len(set(subjects.values())) != 3
    ):
        raise QARejected("Distinct QA accounts required")
    w, m, a = (table(name) for name in ("workspaces", "memberships", "audit_logs"))
    # Historical memberships are safe only in explicitly provisioned AND retired QA workspaces.
    # Reviewer, expired-but-active, unknown and partially retired workspaces still fail closed.
    provision_event = a.alias("qa_provision_event")
    retire_event = a.alias("qa_retire_event")
    retired = select(w.c.id).where(
        w.c.is_demo.is_(True),
        w.c.active.is_(False),
        w.c.expires_at <= func.now(),
        w.c.name.like("RosterDesk QA %"),
        select(provision_event.c.id)
        .join(
            retire_event, retire_event.c.workspace_id == provision_event.c.workspace_id
        )
        .where(
            provision_event.c.workspace_id == w.c.id,
            provision_event.c.entity_id == w.c.id,
            provision_event.c.entity_type == "workspace",
            provision_event.c.action == "qa_provision",
            provision_event.c.actor_id.is_(None),
            provision_event.c.after["purpose"].astext == "acceptance_qa",
            provision_event.c.after["run_id"].astext.is_not(None),
            retire_event.c.entity_id == w.c.id,
            retire_event.c.entity_type == "workspace",
            retire_event.c.action == "qa_retire",
            retire_event.c.actor_id.is_(None),
            retire_event.c.after["purpose"].astext == "acceptance_qa",
            retire_event.c.after["active"].astext == "false",
            retire_event.c.after["run_id"].astext
            == provision_event.c.after["run_id"].astext,
        )
        .exists(),
        ~select(a.c.id)
        .where(a.c.workspace_id == w.c.id, a.c.action == "provision_reviewer")
        .exists(),
    )
    blocked = connection.execute(
        select(func.count())
        .select_from(m)
        .where(
            m.c.auth_user_id.in_(list(subjects.values())),
            m.c.workspace_id.not_in(retired),
        )
    ).scalar_one()
    if blocked:
        raise QARejected(
            "QA account has existing membership; refuse reviewer or reused account"
        )


def validate_qa_collision(connection, fixtures):
    w = table("workspaces")
    for fixture in fixtures:
        if connection.execute(
            select(w.c.id).where(
                (w.c.id == fixture.workspace_id)
                | (w.c.name == fixture.rows["workspaces"][0]["name"])
            )
        ).first():
            raise QARejected("QA workspace identity or name collision")


def retire_qa_workspaces(connection, fixtures, subject, run_id):
    """Retire only the two explicitly provisioned fixtures of this QA run, atomically."""
    w, a = table("workspaces"), table("audit_logs")
    for fixture in fixtures:
        if not qa_provenance(connection, fixture.workspace_id, subject, run_id):
            raise QARejected("QA workspace cleanup mismatch")
        existing = connection.execute(
            select(w.c.active, w.c.expires_at)
            .where(w.c.id == fixture.workspace_id)
            .with_for_update()
        ).one()
        if not existing.active:
            already_retired = connection.execute(
                select(a.c.id).where(
                    a.c.workspace_id == fixture.workspace_id,
                    a.c.entity_id == fixture.workspace_id,
                    a.c.entity_type == "workspace",
                    a.c.action == "qa_retire",
                    a.c.actor_id.is_(None),
                    a.c.after["purpose"].astext == "acceptance_qa",
                    a.c.after["run_id"].astext == str(run_id),
                    a.c.after["active"].astext == "false",
                )
            ).first()
            if (
                already_retired
                and existing.expires_at is not None
                and existing.expires_at <= datetime.now(UTC)
            ):
                continue
            raise QARejected("QA workspace cleanup mismatch")
        updated = connection.execute(
            w.update()
            .where(
                w.c.id == fixture.workspace_id,
                w.c.is_demo.is_(True),
                w.c.active.is_(True),
            )
            .values(
                active=False,
                expires_at=datetime.now(UTC) - timedelta(seconds=1),
                updated_at=datetime.now(UTC),
                version=w.c.version + 1,
            )
        ).rowcount
        if updated != 1:
            raise QARejected("QA workspace cleanup mismatch")
        connection.execute(
            a.insert(),
            dict(
                id=uuid4(),
                workspace_id=fixture.workspace_id,
                action="qa_retire",
                entity_type="workspace",
                entity_id=fixture.workspace_id,
                request_id=uuid4(),
                after={
                    "active": False,
                    "purpose": "acceptance_qa",
                    "run_id": str(run_id),
                },
            ),
        )


REVOKED_SESSION_CODES = {"refresh_token_not_found", "session_not_found"}
SAFE_AUTH_ERROR_CODES = REVOKED_SESSION_CODES | {
    "refresh_token_already_used",
    "validation_failed",
    "bad_json",
    "invalid_grant",
    "invalid_credentials",
    "bad_jwt",
    "user_not_found",
    "session_expired",
    "request_timeout",
    "over_request_rate_limit",
    "unexpected_failure",
}
AUTH_API_VERSION = "2024-01-01"


def sanitized_auth_error(response):
    """Read modern and legacy codes without printing error bodies or unknown strings."""
    try:
        body = response.json()
    except (ValueError, TypeError):
        return "non_json_response"
    if not isinstance(body, dict):
        return "non_object_response"
    # Legacy GoTrue responses may have code=400 and error_code='...'. The SDK
    # sends the version header for the modern string code. Numeric HTTP codes
    # are never revocation evidence; contradictory string codes fail closed.
    codes = {
        value
        for name in ("code", "error_code")
        if isinstance(value := body.get(name), str)
    }
    if len(codes) > 1:
        return "conflicting_error_codes"
    if not codes:
        return "missing_error_code"
    code = codes.pop()
    return code if code in SAFE_AUTH_ERROR_CODES else "unrecognized_error_code"


def verify_logout(client, key, header, refresh_token):
    """Prove refresh before logout, revoke the current rotated session, then probe it."""
    auth_headers = {"apikey": key, "X-Supabase-Api-Version": AUTH_API_VERSION}
    token_url = PROJECT + "/auth/v1/token?grant_type=refresh_token"
    logout_url = PROJECT + "/auth/v1/logout?scope=local"
    before = client.post(
        token_url, headers=auth_headers, json={"refresh_token": refresh_token}
    )
    if before.status_code != 200:
        response = client.post(logout_url, headers={**header, **auth_headers})
        return (
            False,
            f"Pre-logout refresh HTTP {before.status_code}, code={sanitized_auth_error(before)}; fallback logout HTTP {response.status_code}; prior validity unproven",
        )
    try:
        session = before.json()
        access = session["access_token"]
        current_refresh = session["refresh_token"]
        if (
            not isinstance(access, str)
            or not access
            or not isinstance(current_refresh, str)
            or not current_refresh
        ):
            raise ValueError("Incomplete session")
    except (ValueError, KeyError, TypeError):
        response = client.post(logout_url, headers={**header, **auth_headers})
        return (
            False,
            f"Pre-logout refresh HTTP 200 but session pair invalid; fallback logout HTTP {response.status_code}",
        )
    # The pair comes from the same successful TLS-authenticated refresh response.
    # Use the newly returned access token for local logout and its associated
    # current refresh token for the probe, even when the refresh value changed.
    response = client.post(
        logout_url, headers={**auth_headers, "Authorization": "Bearer " + access}
    )
    probe = client.post(
        token_url, headers=auth_headers, json={"refresh_token": current_refresh}
    )
    prefix = f"Pre-logout refresh HTTP 200; rotated={current_refresh != refresh_token}; logout HTTP {response.status_code}; refresh HTTP {probe.status_code}"
    if probe.status_code == 200:
        # An invalidated session should never yield a new pair. Make a scoped
        # cleanup attempt for the unexpected session; keep the assertion failed.
        try:
            refreshed = probe.json()
            fresh_access = refreshed["access_token"]
            if not isinstance(fresh_access, str) or not fresh_access:
                raise ValueError("Incomplete session")
        except (ValueError, KeyError, TypeError):
            return (
                False,
                f"{prefix}; unexpected successful refresh lacked a usable session token; cleanup unverified",
            )
        cleanup = client.post(
            logout_url,
            headers={**auth_headers, "Authorization": "Bearer " + fresh_access},
        )
        return (
            False,
            f"{prefix}; refresh unexpectedly succeeded; cleanup HTTP {cleanup.status_code}",
        )
    code = sanitized_auth_error(probe)
    revoked = (
        probe.status_code in (400, 401, 403, 404) and code in REVOKED_SESSION_CODES
    )
    acknowledged = response.status_code in (200, 204)
    return (
        acknowledged and revoked,
        f"{prefix}; code={code}; explicit revoked-session proof={revoked}",
    )


def record_solver_timing(record, label, result):
    elapsed = result.get("elapsed")
    if (
        isinstance(elapsed, bool)
        or not isinstance(elapsed, (int, float))
        or elapsed < 0
    ):
        record(
            f"{label} solver elapsed",
            "FAIL",
            detail="Numeric solver duration unavailable",
        )
        return
    record(
        f"{label} solver elapsed",
        "PASS",
        detail=f"Solver plus independent validation {elapsed:.3f}s; HTTP latency recorded separately",
    )
    optimization = result.get("optimization_seconds")
    validation = result.get("validation_seconds")
    if any(
        isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0
        for v in (optimization, validation)
    ):
        record(
            f"{label} solver deadline evidence",
            "BLOCKED",
            detail="Hosted API has not exposed optimization and validation breakdown",
        )
        return
    record(
        f"{label} solver deadline evidence",
        "PASS" if optimization <= 10 else "FAIL",
        detail=f"Optimization/model preparation {optimization:.3f}s; independent validation {validation:.3f}s; configured optimization budget 10s",
    )


def private_qa(client, record, browser_dir=None):
    if not sys.stdin.isatty():
        record(
            "Production QA", "BLOCKED", detail="Private interactive terminal required"
        )
        return
    settings = Settings(_env_file=Path(r"D:\RosterDesk-Private\.env.production"))
    validate_project(settings, "byuqoavvvkbyoeuwzrnn")
    key = settings.supabase_publishable_key.get_secret_value()
    runtime = create_runtime_engine(settings)
    try:
        verify_production_runtime(runtime, settings)
        record("Production restricted runtime preflight", "PASS")
    finally:
        runtime.dispose()
    subjects = {}
    headers = {}
    refresh_tokens = {}
    browser_target = None
    mutation_target = None
    manager_credentials = None
    engine = create_migration_engine(settings)
    fixtures = []
    run_id = uuid4()
    created = False
    roles = ("ops_manager", "pod_lead", "employee")
    stage = "login"
    try:
        for role in roles:
            stage = f"login {role}"
            email = getpass.getpass(f"QA {role} email: ")
            password = getpass.getpass(f"QA {role} password: ")
            if role == "ops_manager":
                manager_credentials = (email, password)
            response = client.post(
                PROJECT + "/auth/v1/token?grant_type=password",
                headers={"apikey": key},
                json={
                    "email": email,
                    "password": password,
                },
            )
            if response.status_code != 200:
                raise ValueError("Dedicated QA sign-in failed")
            session = response.json()
            subjects[role] = UUID(session["user"]["id"])
            headers[role] = {"Authorization": "Bearer " + session["access_token"]}
            refresh_tokens[role] = session["refresh_token"]
            record(f"QA {role} login", "PASS")
        stage = "distinct subjects"
        if len(set(subjects.values())) != 3:
            raise QARejected("Distinct QA accounts required")
        w, m = table("workspaces"), table("memberships")
        stage = "construct fictional fixtures"
        now = datetime.now(UTC)
        fixtures = [
            qa_fixture(kind, subjects["ops_manager"], run_id, now)
            for kind in ("intended-feasible", "intentionally-incomplete")
        ]
        stage = "open migration transaction"
        with engine.begin() as connection:
            stage = "migration identity and revision preflight"
            preflight_production(connection)
            record("QA migration identity preflight", "PASS")
            stage = "existing account membership guard"
            counts = qa_membership_counts(connection, subjects)
            record(
                "QA account membership counts",
                "PASS",
                detail=", ".join(f"{role}={count}" for role, count in counts.items())
                + "; historical membership provenance checked next",
            )
            validate_qa_subjects(connection, subjects)
            record("QA account isolation guard", "PASS")
            stage = "QA fixture collision guard"
            validate_qa_collision(connection, fixtures)
            stage = "active workspace cap guard"
            if (
                connection.execute(
                    select(func.count())
                    .select_from(w)
                    .where(
                        w.c.is_demo.is_(True),
                        w.c.active.is_(True),
                        w.c.expires_at > now,
                    )
                ).scalar_one()
                > 8
            ):
                raise ValueError("Active workspace cap would be exceeded")
            record("QA active workspace cap", "PASS")
            for fixture in fixtures:
                stage = f"insert and verify {fixture.kind} fixture"
                insert_new_fixture(connection, fixture)
                record(stage, "PASS", detail="Transaction pending commit")
            for role, code in (("pod_lead", "E01"), ("employee", "E02")):
                stage = f"link {role} membership"
                link_role(
                    connection,
                    fixtures[0].workspace_id,
                    subjects["ops_manager"],
                    subjects[role],
                    code,
                    role,
                )
                record(stage, "PASS", detail="Transaction pending commit")
            stage = "commit isolated QA transaction"
        created = True
        record("Isolated QA fixtures provisioned", "PASS")

        def check(name, method, path, role, predicate, body=None):
            nonlocal stage
            stage = name
            start = time.perf_counter()
            response = client.request(
                method, BACKEND + "/api/v1" + path, headers=headers[role], json=body
            )
            try:
                passed = predicate(response)
            except Exception:
                passed = False
            record(
                name,
                "PASS" if passed else "FAIL",
                time.perf_counter() - start,
                f"HTTP {response.status_code}",
            )
            if not passed:
                raise ValueError("QA assertion failed")
            return response

        manager = "ops_manager"
        feasible = f"/workspaces/{fixtures[0].workspace_id}"
        incomplete = f"/workspaces/{fixtures[1].workspace_id}"
        for role, count in zip(roles, (32, 8, 1), strict=True):
            check(
                f"{role} employee scope",
                "GET",
                feasible + "/employees",
                role,
                lambda r: r.status_code == 200 and len(r.json()) == count,
            )
        for resource, count in (("brands", 25), ("pods", 4), ("processes", 5)):
            check(
                f"QA {resource} count",
                "GET",
                feasible + "/" + resource,
                manager,
                lambda r: r.status_code == 200 and len(r.json()) == count,
            )
        primary = check(
            "QA assignment catalog",
            "GET",
            feasible + "/assignments",
            manager,
            lambda r: r.status_code == 200,
        ).json()
        processes_by_brand = check(
            "QA brand process catalog",
            "GET",
            feasible + "/brand_processes",
            manager,
            lambda r: r.status_code == 200,
        ).json()
        brand_for_process = {row["id"]: row["brand_id"] for row in processes_by_brand}
        brand_staff = {}
        employee_brands = {}
        for assignment in primary:
            brand = brand_for_process[assignment["brand_process_id"]]
            employee = assignment["employee_id"]
            employee_brands.setdefault(employee, set()).add(brand)
            if not assignment["is_backup"]:
                brand_staff.setdefault(brand, set()).add(employee)
        staffing = sorted(len(staff) for staff in brand_staff.values())
        record(
            "QA primary staffing 20 single, 3 double, 2 triple",
            "PASS" if staffing == [1] * 20 + [2] * 3 + [3] * 2 else "FAIL",
        )
        record(
            "QA multi-brand assignment eligibility",
            "PASS"
            if any(len(brands) > 1 for brands in employee_brands.values())
            else "FAIL",
        )
        check(
            "Cross-workspace lead denial",
            "GET",
            incomplete + "/employees",
            "pod_lead",
            lambda r: r.status_code == 404,
        )
        check(
            "Cross-workspace employee denial",
            "GET",
            incomplete + "/employees",
            "employee",
            lambda r: r.status_code == 404,
        )
        for role in ("employee", "pod_lead"):
            check(
                f"{role} generation denial",
                "POST",
                feasible + "/rosters/generate",
                role,
                lambda r: r.status_code == 403,
                {"month": "2026-12-01"},
            )
        from backend.app.api.schemas import Assignment, Employee

        outside = next(
            row for row in fixtures[0].rows["employees"] if row["code"] == "E09"
        )
        employee_payload = Employee.model_validate(
            {field: outside[field] for field in Employee.model_fields}
        ).model_dump(mode="json")
        employee_url = (
            feasible
            + f"/employees/{outside['id']}?expected_version={outside['version']}"
        )
        check(
            "Lead cross-pod employee update denied",
            "PUT",
            employee_url,
            "pod_lead",
            lambda r: r.status_code == 404,
            employee_payload,
        )
        check(
            "Employee modification denied",
            "PUT",
            employee_url,
            "employee",
            lambda r: r.status_code == 403,
            employee_payload,
        )
        check(
            "Stale resource revision denied",
            "PUT",
            feasible
            + f"/employees/{outside['id']}?expected_version={outside['version'] + 1}",
            manager,
            lambda r: r.status_code == 409,
            employee_payload,
        )
        check(
            "Invalid employee capacity safe rejection",
            "PUT",
            employee_url,
            manager,
            lambda r: (
                r.status_code == 422
                and r.json() == {"detail": "Invalid request fields"}
            ),
            {**employee_payload, "capacity": 101},
        )
        check(
            "Mass assignment safe rejection",
            "PUT",
            employee_url,
            manager,
            lambda r: (
                r.status_code == 422
                and r.json() == {"detail": "Invalid request fields"}
            ),
            {**employee_payload, "workspace_id": str(fixtures[1].workspace_id)},
        )
        assignment = fixtures[0].rows["assignments"][0]
        assignment_payload = Assignment.model_validate(
            {field: assignment[field] for field in Assignment.model_fields}
        ).model_dump(mode="json")
        check(
            "Employee assignment modification denied",
            "PUT",
            feasible
            + f"/assignments/{assignment['id']}?expected_version={assignment['version']}",
            "employee",
            lambda r: r.status_code == 403,
            assignment_payload,
        )
        for fixture, path, publishable in zip(
            fixtures, (feasible, incomplete), (True, False), strict=True
        ):
            generated = check(
                f"{fixture.kind} hosted solve",
                "POST",
                path + "/rosters/generate",
                manager,
                lambda r: (
                    r.status_code == 200
                    and bool(r.json().get("roster_id"))
                    and r.json()["publishable"] is publishable
                ),
                {"month": "2026-12-01"},
            ).json()
            record_solver_timing(record, fixture.kind, generated)
            url = path + "/rosters/" + generated["roster_id"]
            view = check(
                f"{fixture.kind} persisted roster",
                "GET",
                url,
                manager,
                lambda r: r.status_code == 200 and len(r.json()["entries"]) == 992,
            ).json()
            check(
                f"{fixture.kind} independent validation",
                "GET",
                url + "/validate",
                manager,
                lambda r: (
                    r.status_code == 200
                    and r.json()["hard_valid"]
                    and r.json()["publishable"] is publishable
                ),
            )
            check(
                f"{fixture.kind} CSV",
                "GET",
                url + "/export",
                manager,
                lambda r: (
                    r.status_code == 200
                    and "text/csv" in r.headers.get("content-type", "")
                ),
            )
            if publishable:
                employee_row = next(
                    e for e in view["entries"] if e["employee_code"] == "E01"
                )
                browser_target = dict(
                    workspace_id=str(fixture.workspace_id),
                    month="2026-12",
                    roster_id=generated["roster_id"],
                    days=len({e["date"] for e in view["entries"]}),
                    employees=len({e["employee_id"] for e in view["entries"]}),
                    brands=25,
                    processes=5,
                    employee_id=employee_row["employee_id"],
                    pod_id=employee_row["pod_id"],
                )
                check(
                    "Employee publish denial",
                    "POST",
                    url + "/publish",
                    "employee",
                    lambda r: r.status_code == 403,
                    {"expected_version": view["roster"]["version"]},
                )
            check(
                f"{fixture.kind} publication",
                "POST",
                url + "/publish",
                manager,
                lambda r: r.status_code == (200 if publishable else 409),
                {"expected_version": view["roster"]["version"]},
            )
            if not publishable:
                brands = {row["name"][:3]: row["id"] for row in fixture.rows["brands"]}
                processes = {
                    row["code"]: row["id"] for row in fixture.rows["processes"]
                }
                bps = {
                    (row["brand_id"], row["process_id"]): str(row["id"])
                    for row in fixture.rows["brand_processes"]
                }
                b13 = bps[brands["B13"], processes["CS"]]
                b01 = {
                    str(row["id"])
                    for row in fixture.rows["brand_processes"]
                    if row["brand_id"] == brands["B01"]
                }
                shortages = [
                    c for c in view["conflicts"] if c["type"] == "capacity_shortage"
                ]
                record(
                    "B01 single-resource shortage",
                    "PASS"
                    if any(c["brand_process_id"] in b01 for c in shortages)
                    else "FAIL",
                )
                record(
                    "B13 sufficient and insufficient capacity",
                    "PASS"
                    if any(
                        c["brand_process_id"] == b13 and c["date"] == "2026-12-16"
                        for c in shortages
                    )
                    and not any(
                        c["brand_process_id"] == b13 and c["date"] == "2026-12-15"
                        for c in shortages
                    )
                    else "FAIL",
                )
                target = bps[brands["B03"], processes["NDR"]]
                entry = next(
                    e
                    for e in view["entries"]
                    if e["employee_code"] == "E02" and e["date"] == "2026-12-10"
                )
                allocations = [
                    a
                    for a in view["allocations"]
                    if a["roster_entry_id"] == entry["id"]
                ]
                missing = next(
                    a for a in allocations if a["brand_process_id"] == target
                )
                edit = {
                    "employee_id": entry["employee_id"],
                    "date": entry["date"],
                    "expected_version": view["roster"]["version"],
                    "allocations": [
                        {
                            key: a[key]
                            for key in (
                                "brand_process_id",
                                "shift_id",
                                "capacity_points",
                            )
                        }
                        for a in allocations
                        if a["brand_process_id"] != target
                    ],
                }
                check(
                    "Manual allocation edit",
                    "POST",
                    url + "/edit",
                    manager,
                    lambda r: r.status_code == 200,
                    edit,
                )
                check(
                    "Stale version rejected",
                    "POST",
                    url + "/edit",
                    manager,
                    lambda r: r.status_code == 409,
                    edit,
                )
                check(
                    "Eligible B03 backup",
                    "POST",
                    url + "/backups",
                    manager,
                    lambda r: (
                        r.status_code == 200
                        and any(
                            c["allocation"]["employee_id"] == entry["employee_id"]
                            and c["allocation"]["points"] >= 30
                            for c in r.json()
                        )
                    ),
                    {
                        "brand_process_id": target,
                        "date": "2026-12-10",
                        "shift_id": missing["shift_id"],
                    },
                )
                working = next(
                    e
                    for e in view["entries"]
                    if e["employee_code"] == "E01" and e["work_status"] == "work"
                )
                leave = check(
                    "Create QA leave",
                    "POST",
                    path + "/leave_requests",
                    manager,
                    lambda r: r.status_code == 200,
                    {
                        "employee_id": working["employee_id"],
                        "start_date": working["date"],
                        "end_date": working["date"],
                        "type": "leave",
                    },
                ).json()["resource"]
                check(
                    "Approve QA leave",
                    "POST",
                    path + "/leave_requests/" + leave["id"] + "/decision",
                    manager,
                    lambda r: r.status_code == 200,
                    {"expected_version": leave["version"], "status": "approved"},
                )
                check(
                    "Input revision stale and invalid",
                    "GET",
                    url + "/validate",
                    manager,
                    lambda r: (
                        r.status_code == 200
                        and r.json()["stale"]
                        and not r.json()["hard_valid"]
                    ),
                )
                regenerated = check(
                    "Regeneration after leave",
                    "POST",
                    path + "/rosters/generate",
                    manager,
                    lambda r: r.status_code == 200 and not r.json()["publishable"],
                    {"month": "2026-12-01", "baseline_id": generated["roster_id"]},
                ).json()
                record_solver_timing(record, "Regeneration", regenerated)
                revised = check(
                    "Regenerated draft persisted",
                    "GET",
                    path + "/rosters/" + regenerated["roster_id"],
                    manager,
                    lambda r: r.status_code == 200 and len(r.json()["entries"]) == 992,
                ).json()
                employee_row = next(
                    e for e in revised["entries"] if e["employee_code"] == "E01"
                )
                from scripts.browser_acceptance import choose_manual_edit

                mutation_target = dict(
                    manual_edit=choose_manual_edit(revised),
                    workspace_id=str(fixture.workspace_id),
                    month="2026-12",
                    roster_id=regenerated["roster_id"],
                    days=len({e["date"] for e in revised["entries"]}),
                    employees=len({e["employee_id"] for e in revised["entries"]}),
                    brands=25,
                    processes=5,
                    employee_id=employee_row["employee_id"],
                    pod_id=employee_row["pod_id"],
                    shift_id=str(fixture.rows["shifts"][0]["id"]),
                )
        stage = "browser walkthrough"
        if browser_dir and manager_credentials:
            from scripts.browser_acceptance import walkthrough

            walkthrough(
                browser_dir,
                record,
                manager_credentials,
                browser_target,
                mutation_target,
            )
        elif browser_dir:
            record(
                "Production browser mutation scenarios",
                "BLOCKED",
                detail="Browser category and generated target required",
            )
    except Exception as error:
        record("Production QA sequence", "FAIL", detail=safe_diagnostic(stage, error))
        if not created:
            record("QA provisioning commit", "BLOCKED", detail="Commit not confirmed")
            if fixtures:
                try:
                    with engine.begin() as connection:
                        connection.execute(text("SET TRANSACTION READ ONLY"))
                        preflight_production(connection)
                        ids = [fixture.workspace_id for fixture in fixtures]
                        workspaces = connection.execute(
                            select(func.count()).select_from(w).where(w.c.id.in_(ids))
                        ).scalar_one()
                        memberships = connection.execute(
                            select(func.count())
                            .select_from(m)
                            .where(m.c.workspace_id.in_(ids))
                        ).scalar_one()
                    record(
                        "QA rollback footprint",
                        "PASS" if workspaces == memberships == 0 else "BLOCKED",
                        detail=f"Matching workspaces={workspaces}; memberships={memberships}; existing resources preserved",
                    )
                except Exception as verification_error:
                    record(
                        "QA rollback footprint",
                        "BLOCKED",
                        detail=safe_diagnostic(
                            "read-only rollback verification", verification_error
                        ),
                    )
    finally:
        if created:
            try:
                with engine.begin() as connection:
                    preflight_production(connection)
                    retire_qa_workspaces(
                        connection, fixtures, subjects["ops_manager"], run_id
                    )
                record(
                    "QA workspace retirement",
                    "PASS",
                    detail="Only newly created QA workspaces disabled; immutable history retained",
                )
                for fixture in fixtures:
                    response = client.get(
                        BACKEND
                        + f"/api/v1/workspaces/{fixture.workspace_id}/employees",
                        headers=headers["ops_manager"],
                    )
                    record(
                        "Retired QA workspace denied",
                        "PASS" if response.status_code == 404 else "FAIL",
                    )
            except Exception as error:
                record(
                    "QA workspace retirement",
                    "FAIL",
                    detail=safe_diagnostic("retire or verify QA workspaces", error),
                )
        for role, header in headers.items():
            try:
                success, detail = verify_logout(
                    client, key, header, refresh_tokens[role]
                )
                record(
                    f"QA {role} logout", "PASS" if success else "FAIL", detail=detail
                )
            except Exception as error:
                record(
                    f"QA {role} logout",
                    "FAIL",
                    detail=safe_diagnostic("session retirement verification", error),
                )
        engine.dispose()
