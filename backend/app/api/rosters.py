"""Roster projection, manual edits, independent validation and publication."""

from dataclasses import asdict, replace
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import func, select

from ..core.authorization import AccessDenied, table
from ..scheduling.calendar import days, open_slots
from ..scheduling.domain import Allocation
from ..scheduling.persistence import load_locked, roster_allocations, work_status
from ..scheduling.snapshot import fingerprint, json_value
from ..scheduling.validator import backup_candidates, validate
from .resources import (
    ConflictError,
    audit,
    check_brand_process,
    check_employee,
    employee_scope,
    mark_inputs_changed,
    resource_query,
    scoped_row,
)


def list_rosters(connection, principal, month=None):
    t = table("rosters")
    query = select(t).where(t.c.workspace_id == principal.workspace_id)
    if month:
        query = query.where(t.c.month == month)
    if principal.role == "employee":
        query = query.where(t.c.status == "published")
    return [
        dict(r)
        for r in connection.execute(
            query.order_by(t.c.month.desc(), t.c.revision_no.desc()).limit(100)
        ).mappings()
    ]


def roster_row(connection, principal, roster_id, *, lock=False):
    roster = scoped_row(connection, "rosters", principal.workspace_id, roster_id, lock=lock)
    if principal.role == "employee" and roster["status"] != "published":
        raise AccessDenied("Roster unavailable")
    return roster


def roster_view(connection, principal, roster_id):
    roster = roster_row(connection, principal, roster_id)
    w = principal.workspace_id
    e, employee, a, bp, b, p, s, c = (
        table(n)
        for n in (
            "roster_entries",
            "employees",
            "roster_allocations",
            "brand_processes",
            "brands",
            "processes",
            "shifts",
            "conflicts",
        )
    )
    entry_query = (
        select(
            e,
            employee.c.name.label("employee_name"),
            employee.c.code.label("employee_code"),
            employee.c.pod_id,
        )
        .join(
            employee,
            (employee.c.id == e.c.employee_id) & (employee.c.workspace_id == e.c.workspace_id),
        )
        .where(
            e.c.workspace_id == w, e.c.roster_id == roster_id, employee_scope(principal, employee)
        )
    )
    entries = [
        dict(r)
        for r in connection.execute(entry_query.order_by(e.c.date, employee.c.code)).mappings()
    ]
    entry_ids = [r["id"] for r in entries]
    allocation_query = (
        select(
            a,
            b.c.name.label("brand_name"),
            p.c.name.label("process_name"),
            s.c.name.label("shift_name"),
            bp.c.brand_id,
            bp.c.process_id,
        )
        .join(bp, (bp.c.id == a.c.brand_process_id) & (bp.c.workspace_id == a.c.workspace_id))
        .join(b, (b.c.id == bp.c.brand_id) & (b.c.workspace_id == bp.c.workspace_id))
        .join(p, (p.c.id == bp.c.process_id) & (p.c.workspace_id == bp.c.workspace_id))
        .join(s, (s.c.id == a.c.shift_id) & (s.c.workspace_id == a.c.workspace_id))
        .where(a.c.workspace_id == w, a.c.roster_entry_id.in_(entry_ids))
    )
    allocations = [dict(r) for r in connection.execute(allocation_query).mappings()]
    query = select(c).where(c.c.workspace_id == w, c.c.roster_id == roster_id)
    scope_ids = None
    if principal.role == "pod_lead":
        scope_ids = set(
            connection.execute(
                resource_query(principal, "brand_processes").with_only_columns(bp.c.id)
            ).scalars()
        )
    if principal.role != "ops_manager":
        own = c.c.employee_id.in_({r["employee_id"] for r in entries})
        if scope_ids is not None:
            own = own | (c.c.employee_id.is_(None) & c.c.brand_process_id.in_(scope_ids))
        query = query.where(own)
    conflicts = [dict(r) for r in connection.execute(query.order_by(c.c.date, c.c.id)).mappings()]
    # Aggregate only authorized brand coverage without exposing cross-pod employee records.
    coverage = []
    if principal.role != "employee":
        snapshots = table("roster_input_snapshots")
        payload = connection.execute(
            select(snapshots.c.payload)
            .where(snapshots.c.workspace_id == w, snapshots.c.roster_id == roster_id)
            .order_by(snapshots.c.snapshot_no.desc())
            .limit(1)
        ).scalar_one_or_none()
        if payload:
            aggregate = (
                select(
                    a.c.brand_process_id,
                    e.c.date,
                    a.c.shift_id,
                    func.sum(a.c.capacity_points).label("points"),
                    func.count(func.distinct(e.c.employee_id)).label("people"),
                )
                .join(e, (e.c.id == a.c.roster_entry_id) & (e.c.workspace_id == a.c.workspace_id))
                .where(e.c.workspace_id == w, e.c.roster_id == roster_id)
                .group_by(a.c.brand_process_id, e.c.date, a.c.shift_id)
            )
            if scope_ids is not None:
                aggregate = aggregate.where(a.c.brand_process_id.in_(scope_ids))
            totals = {
                (str(row.brand_process_id), row.date.isoformat(), str(row.shift_id)): (
                    row.points,
                    row.people,
                )
                for row in connection.execute(aggregate)
            }
            visible = None if scope_ids is None else {str(value) for value in scope_ids}
            for slot in payload.get("slots", []):
                if visible is not None and slot["brand_process_id"] not in visible:
                    continue
                key = (slot["brand_process_id"], slot["day"], slot["shift_id"])
                points, people = totals.get(key, (0, 0))
                coverage.append({**slot, "assigned_capacity": points, "assigned_headcount": people})
    return {
        "roster": dict(roster),
        "entries": entries,
        "allocations": allocations,
        "conflicts": conflicts,
        "coverage": coverage,
    }


def locked_draft(connection, principal, roster_id, expected_version):
    roster = roster_row(connection, principal, roster_id, lock=True)
    if roster["status"] != "draft" or roster["version"] != expected_version:
        raise ConflictError("Draft version or status changed")
    snapshot = load_locked(
        connection,
        principal.workspace_id,
        principal.membership_id,
        roster["month"],
        roster["previous_roster_id"],
        manager_only=principal.role == "ops_manager",
    )
    if roster["input_revision"] != snapshot.revision:
        raise ConflictError("Scheduling inputs changed; regenerate")
    history = table("roster_input_snapshots")
    prior = connection.execute(
        select(history.c.payload)
        .where(history.c.workspace_id == principal.workspace_id, history.c.roster_id == roster_id)
        .order_by(history.c.snapshot_no.desc())
        .limit(1)
    ).scalar_one_or_none()
    if prior and prior.get("fingerprint") != fingerprint(snapshot):
        raise ConflictError("Scheduling snapshot changed; regenerate")
    return roster, snapshot


def validate_records(connection, principal, roster, snapshot, allocations):
    checked = validate(snapshot, allocations)
    if not checked.hard_valid:
        raise ValueError("Roster violates mandatory scheduling constraints")
    e = table("roster_entries")
    rows = (
        connection.execute(
            select(e).where(
                e.c.workspace_id == principal.workspace_id, e.c.roster_id == roster["id"]
            )
        )
        .mappings()
        .all()
    )
    expected = {
        (employee.id, day): employee for employee in snapshot.employees for day in days(snapshot)
    }
    if {(r["employee_id"], r["date"]) for r in rows} != set(expected):
        raise ValueError("Roster employee-date entries are inconsistent")
    working = {(a.employee_id, a.day) for a in allocations}
    if any(
        row["work_status"]
        != work_status(
            snapshot,
            expected[row["employee_id"], row["date"]],
            row["date"],
            (row["employee_id"], row["date"]) in working,
        )
        for row in rows
    ):
        raise ValueError("Roster work status is inconsistent")
    return checked


def save_conflicts(connection, principal, roster_id, checked):
    t = table("conflicts")
    connection.execute(
        t.delete().where(t.c.workspace_id == principal.workspace_id, t.c.roster_id == roster_id)
    )
    if checked.conflicts:
        connection.execute(
            t.insert(),
            [
                dict(
                    id=uuid4(),
                    workspace_id=principal.workspace_id,
                    roster_id=roster_id,
                    date=c.day,
                    type=c.code.value,
                    severity=c.severity,
                    employee_id=c.employee_id,
                    brand_process_id=c.brand_process_id,
                    shift_id=c.shift_id,
                    details=json_value(asdict(c)),
                )
                for c in checked.conflicts
            ],
        )


def save_snapshot(connection, principal, roster_id, snapshot, purpose, checked):
    t = table("roster_input_snapshots")
    number = (
        connection.execute(
            select(func.coalesce(func.max(t.c.snapshot_no), 0)).where(
                t.c.workspace_id == principal.workspace_id, t.c.roster_id == roster_id
            )
        ).scalar_one()
        + 1
    )
    connection.execute(
        t.insert(),
        dict(
            id=uuid4(),
            workspace_id=principal.workspace_id,
            roster_id=roster_id,
            input_revision=snapshot.revision,
            snapshot_no=number,
            schema_version=1,
            purpose=purpose,
            payload={
                "input": json_value(asdict(snapshot)),
                "fingerprint": fingerprint(snapshot),
                "slots": json_value([asdict(slot) for slot in open_slots(snapshot)]),
                "publishable": checked.publishable,
            },
        ),
    )


def edit_entry(connection, principal, roster_id, request):
    if principal.role == "employee":
        raise AccessDenied("Draft editing unavailable")
    roster, snapshot = locked_draft(connection, principal, roster_id, request.expected_version)
    check_employee(connection, principal, request.employee_id)
    e, a, r = (table(n) for n in ("roster_entries", "roster_allocations", "rosters"))
    entry = (
        connection.execute(
            select(e)
            .where(
                e.c.workspace_id == principal.workspace_id,
                e.c.roster_id == roster_id,
                e.c.employee_id == request.employee_id,
                e.c.date == request.date,
            )
            .with_for_update()
        )
        .mappings()
        .one_or_none()
    )
    if entry is None:
        raise AccessDenied("Roster entry unavailable")
    actual = roster_allocations(connection, principal.workspace_id, roster_id)
    previous = [v for v in actual if (v.employee_id, v.day) == (request.employee_id, request.date)]
    for v in (*previous, *request.allocations):
        check_brand_process(connection, principal, v.brand_process_id)
    proposed = tuple(v for v in actual if v not in previous) + tuple(
        Allocation(
            request.employee_id, v.brand_process_id, request.date, v.shift_id, v.capacity_points
        )
        for v in request.allocations
    )
    checked = validate(snapshot, proposed)
    if not checked.hard_valid:
        raise ValueError("Edit violates mandatory scheduling constraints")
    connection.execute(
        a.delete().where(
            a.c.workspace_id == principal.workspace_id, a.c.roster_entry_id == entry["id"]
        )
    )
    if request.allocations:
        connection.execute(
            a.insert(),
            [
                dict(
                    id=uuid4(),
                    workspace_id=principal.workspace_id,
                    roster_entry_id=entry["id"],
                    **v.model_dump(),
                )
                for v in request.allocations
            ],
        )
    employee = next(v for v in snapshot.employees if v.id == request.employee_id)
    now = datetime.now(UTC)
    connection.execute(
        e.update()
        .where(e.c.workspace_id == principal.workspace_id, e.c.id == entry["id"])
        .values(
            work_status=work_status(snapshot, employee, request.date, bool(request.allocations)),
            version=e.c.version + 1,
            updated_at=now,
        )
    )
    connection.execute(
        r.update()
        .where(r.c.workspace_id == principal.workspace_id, r.c.id == roster_id)
        .values(version=r.c.version + 1, solver_status=None, updated_at=now)
    )
    save_conflicts(connection, principal, roster_id, checked)
    save_snapshot(connection, principal, roster_id, snapshot, "edited", checked)
    audit(
        connection,
        principal,
        "edit_entry",
        "roster",
        roster_id,
        {"allocations": json_value([asdict(v) for v in previous])},
        {
            "employee_id": str(request.employee_id),
            "date": request.date.isoformat(),
            "allocations": json_value([v.model_dump() for v in request.allocations]),
        },
    )
    return {"version": request.expected_version + 1, "publishable": checked.publishable}


def publish(connection, principal, roster_id, request):
    principal.require_manager()
    roster, snapshot = locked_draft(connection, principal, roster_id, request.expected_version)
    allocations = roster_allocations(connection, principal.workspace_id, roster_id)
    checked = validate_records(connection, principal, roster, snapshot, allocations)
    if not checked.publishable:
        raise ConflictError("Critical coverage or boundary conflicts prevent publication")
    save_conflicts(connection, principal, roster_id, checked)
    r = table("rosters")
    now = datetime.now(UTC)
    # Publication changes adjacent context and therefore workspace revision.
    revision = mark_inputs_changed(connection, principal)
    connection.execute(
        r.update()
        .where(
            r.c.workspace_id == principal.workspace_id,
            r.c.month == roster["month"],
            r.c.status == "published",
        )
        .values(status="superseded", superseded_at=now, version=r.c.version + 1, updated_at=now)
    )
    connection.execute(
        r.update()
        .where(r.c.workspace_id == principal.workspace_id, r.c.id == roster_id)
        .values(
            status="published",
            published_by=principal.membership_id,
            published_at=now,
            input_revision=revision,
            version=r.c.version + 1,
            updated_at=now,
        )
    )
    save_snapshot(
        connection, principal, roster_id, replace(snapshot, revision=revision), "published", checked
    )
    audit(
        connection,
        principal,
        "publish_roster",
        "roster",
        roster_id,
        {"status": "draft"},
        {"status": "published", "input_revision": revision},
    )
    return {
        "status": "published",
        "version": request.expected_version + 1,
        "input_revision": revision,
    }


def backup(connection, principal, roster_id, request):
    if principal.role == "employee":
        raise AccessDenied("Backup analysis unavailable")
    check_brand_process(connection, principal, request.brand_process_id)
    roster = roster_row(connection, principal, roster_id)
    snapshot = load_locked(
        connection,
        principal.workspace_id,
        principal.membership_id,
        roster["month"],
        manager_only=principal.role == "ops_manager",
    )
    slot = next(
        (
            s
            for s in open_slots(snapshot)
            if s.key == (request.brand_process_id, request.date, request.shift_id)
        ),
        None,
    )
    if slot is None:
        raise ValueError("Coverage slot unavailable")
    allocations = roster_allocations(connection, principal.workspace_id, roster_id)
    candidates = backup_candidates(snapshot, allocations, slot)
    if principal.role == "pod_lead":
        employees = table("employees")
        allowed_ids = set(
            connection.execute(
                resource_query(principal, "employees").with_only_columns(employees.c.id)
            ).scalars()
        )
        candidates = tuple(c for c in candidates if c.allocation.employee_id in allowed_ids)
    return [asdict(c) for c in candidates]
