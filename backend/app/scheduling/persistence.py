"""Workspace-scoped snapshot reads and atomic draft writes.

Callers supply a trusted, authenticated manager membership identifier. The
integration harness uses fictional active manager memberships.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from datetime import date, time
from threading import Lock
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.engine import Connection, Engine

from ..models import Base
from .calendar import daily_capacity, days, interval, open_slots, required_boundary_dates
from .domain import Allocation, Boundary, Shift, Snapshot
from .optimizer import SolveBusyError, SolveResult, solve
from .snapshot import fingerprint, json_value, snapshot_from_rows
from .validator import validate

INPUT_TABLES = (
    "pods",
    "employees",
    "brands",
    "processes",
    "brand_processes",
    "employee_skills",
    "assignments",
    "shifts",
    "coverage_rules",
    "holidays",
    "availability",
    "leave_requests",
    "weekly_off_rules",
    "employee_preferences",
    "boundary_context",
)


class StaleSnapshotError(RuntimeError):
    """Source inputs changed during solve."""


def table(name):
    return Base.metadata.tables[f"rosterdesk.{name}"]


def scoped(connection: Connection, name: str, workspace_id: UUID, *conditions):
    t = table(name)
    return (
        connection.execute(select(t).where(t.c.workspace_id == workspace_id, *conditions))
        .mappings()
        .all()
    )


def lock_workspace(
    connection: Connection, workspace_id: UUID, actor_id: UUID, *, manager_only: bool = True
):
    w = table("workspaces")
    workspace = (
        connection.execute(
            select(w)
            .where(
                w.c.id == workspace_id,
                w.c.active.is_(True),
                (w.c.expires_at.is_(None) | (w.c.expires_at > func.now())),
            )
            .with_for_update()
        )
        .mappings()
        .one_or_none()
    )
    m = table("memberships")
    actor = connection.execute(
        select(m.c.id).where(
            m.c.workspace_id == workspace_id,
            m.c.id == actor_id,
            m.c.active.is_(True),
            m.c.role.in_(("ops_manager",) if manager_only else ("ops_manager", "pod_lead")),
        )
    ).scalar_one_or_none()
    if workspace is None or actor is None:
        raise PermissionError("Workspace manager required")
    return workspace


def roster_allocations(connection, workspace_id, roster_id):
    e, a = table("roster_entries"), table("roster_allocations")
    query = (
        select(e.c.employee_id, e.c.date, a.c.brand_process_id, a.c.shift_id, a.c.capacity_points)
        .join(a, (a.c.roster_entry_id == e.c.id) & (a.c.workspace_id == e.c.workspace_id))
        .where(e.c.workspace_id == workspace_id, e.c.roster_id == roster_id)
    )
    return tuple(
        sorted(
            (
                Allocation(r.employee_id, r.brand_process_id, r.date, r.shift_id, r.capacity_points)
                for r in connection.execute(query)
            ),
            key=lambda a: (a.employee_id, a.slot_key),
        )
    )


def load_locked(
    connection: Connection,
    workspace_id: UUID,
    actor_id: UUID,
    month: date,
    baseline_id: UUID | None = None,
    *,
    manager_only: bool = True,
) -> Snapshot:
    workspace = lock_workspace(connection, workspace_id, actor_id, manager_only=manager_only)
    rows = {name: scoped(connection, name, workspace_id) for name in INPUT_TABLES}
    rows["workspaces"] = [workspace]
    snapshot = snapshot_from_rows(workspace_id, month, rows)
    needed = required_boundary_dates(snapshot)
    boundary = {(b.employee_id, b.day): b for b in snapshot.boundary}
    rosters = table("rosters")
    published = scoped(
        connection,
        "rosters",
        workspace_id,
        rosters.c.status == "published",
        rosters.c.month.in_({d.replace(day=1) for d in needed}),
    )
    for roster in published:
        rid = roster["id"]
        e = table("roster_entries")
        entries = scoped(
            connection, "roster_entries", workspace_id, e.c.roster_id == rid, e.c.date.in_(needed)
        )
        s = table("roster_input_snapshots")
        versions = scoped(
            connection,
            "roster_input_snapshots",
            workspace_id,
            s.c.roster_id == rid,
            s.c.purpose == "published",
        )
        catalog = {}
        if versions:
            for shift in versions[0]["payload"].get("input", {}).get("shifts", []):
                catalog[UUID(shift["id"])] = Shift(
                    UUID(shift["id"]),
                    time.fromisoformat(shift["start"]),
                    time.fromisoformat(shift["end"]),
                )
        actual = {}
        for a in roster_allocations(connection, workspace_id, rid):
            actual.setdefault((a.employee_id, a.day), set()).add(a.shift_id)
        # Published history supersedes explicit context even if a historical entry is missing.
        for employee in snapshot.employees:
            for day in needed:
                if day.replace(day=1) == roster["month"]:
                    boundary[employee.id, day] = Boundary(employee.id, day, "unknown")
        for entry in entries:
            key = entry["employee_id"], entry["date"]
            if key not in boundary:
                continue
            used = actual.get(key, set())
            if entry["work_status"] != "work" and not used:
                boundary[key] = Boundary(*key, "off")
            elif entry["work_status"] == "work" and len(used) == 1 and next(iter(used)) in catalog:
                boundary[key] = Boundary(*key, "work", *interval(catalog[next(iter(used))], key[1]))
    snapshot = replace(snapshot, boundary=tuple(boundary[k] for k in sorted(boundary)))
    if baseline_id is not None:
        baseline = scoped(
            connection,
            "rosters",
            workspace_id,
            rosters.c.id == baseline_id,
            rosters.c.month == month,
            rosters.c.status.in_(("draft", "published")),
        )
        if not baseline:
            raise ValueError("Baseline roster unavailable")
        snapshot = replace(
            snapshot,
            baseline_id=baseline_id,
            baseline_version=baseline[0]["version"],
            baseline=roster_allocations(connection, workspace_id, baseline_id),
        )
    return snapshot


def load_snapshot(
    engine: Engine, workspace_id: UUID, actor_id: UUID, month: date, baseline_id: UUID | None = None
) -> Snapshot:
    with engine.begin() as connection:
        return load_locked(connection, workspace_id, actor_id, month, baseline_id)


def work_status(snapshot, employee, day, working):
    if working:
        return "work"
    for absence in snapshot.absences:
        if (
            absence.employee_id == employee.id
            and absence.approved
            and absence.start <= day <= absence.end
        ):
            return "comp_off" if absence.comp_off else "leave"
    if day in snapshot.holidays and not employee.holiday_work_allowed:
        return "holiday"
    if daily_capacity(snapshot, employee, day) == 0:
        if employee.capacity == 0 or any(
            a.employee_id == employee.id and a.day == day and a.capacity == 0
            for a in snapshot.availability
        ):
            return "unavailable"
    return "off"


def persist_locked(
    connection: Connection, snapshot: Snapshot, result: SolveResult, actor_id: UUID
) -> UUID:
    current = load_locked(
        connection, snapshot.workspace_id, actor_id, snapshot.month, snapshot.baseline_id
    )
    if fingerprint(current) != fingerprint(snapshot):
        raise StaleSnapshotError("Scheduling input or baseline changed")
    if result.allocations is None or result.status not in {"OPTIMAL", "FEASIBLE", "UNKNOWN"}:
        raise ValueError("No usable solver candidate")
    checked = validate(current, result.allocations, current.revision)
    if not checked.hard_valid:
        raise ValueError("Candidate violates mandatory constraints")
    workspace_id = snapshot.workspace_id
    roster = table("rosters")
    revision = (
        connection.execute(
            select(func.coalesce(func.max(roster.c.revision_no), 0)).where(
                roster.c.workspace_id == workspace_id, roster.c.month == snapshot.month
            )
        ).scalar_one()
        + 1
    )
    rid = uuid4()
    connection.execute(
        roster.insert(),
        dict(
            id=rid,
            workspace_id=workspace_id,
            month=snapshot.month,
            status="draft",
            input_revision=snapshot.revision,
            revision_no=revision,
            solver_status=result.status,
            previous_roster_id=snapshot.baseline_id,
        ),
    )
    working = {(a.employee_id, a.day) for a in result.allocations}
    entries = {(e.id, d): uuid4() for e in snapshot.employees for d in days(snapshot)}
    entry_rows = [
        dict(
            id=entries[e.id, d],
            workspace_id=workspace_id,
            roster_id=rid,
            employee_id=e.id,
            date=d,
            work_status=work_status(snapshot, e, d, (e.id, d) in working),
        )
        for e in snapshot.employees
        for d in days(snapshot)
    ]
    if entry_rows:
        connection.execute(table("roster_entries").insert(), entry_rows)
    if result.allocations:
        connection.execute(
            table("roster_allocations").insert(),
            [
                dict(
                    id=uuid4(),
                    workspace_id=workspace_id,
                    roster_entry_id=entries[a.employee_id, a.day],
                    brand_process_id=a.brand_process_id,
                    shift_id=a.shift_id,
                    capacity_points=a.points,
                )
                for a in result.allocations
            ],
        )
    if checked.conflicts:
        connection.execute(
            table("conflicts").insert(),
            [
                dict(
                    id=uuid4(),
                    workspace_id=workspace_id,
                    roster_id=rid,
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
    payload = dict(
        input=json_value(asdict(snapshot)),
        fingerprint=fingerprint(snapshot),
        slots=json_value([asdict(slot) for slot in open_slots(snapshot)]),
        status=result.status,
        proven=list(result.proven),
        objectives=result.objectives,
        publishable=checked.publishable,
    )
    connection.execute(
        table("roster_input_snapshots").insert(),
        dict(
            id=uuid4(),
            workspace_id=workspace_id,
            roster_id=rid,
            input_revision=snapshot.revision,
            snapshot_no=1,
            schema_version=1,
            purpose="generated",
            payload=payload,
        ),
    )
    connection.execute(
        table("audit_logs").insert(),
        dict(
            id=uuid4(),
            workspace_id=workspace_id,
            actor_id=actor_id,
            action="generate_roster",
            entity_type="roster",
            entity_id=rid,
            request_id=uuid4(),
            after=dict(
                input_revision=snapshot.revision,
                status=result.status,
                publishable=checked.publishable,
            ),
        ),
    )
    return rid


def persist_draft(engine: Engine, snapshot: Snapshot, result: SolveResult, actor_id: UUID) -> UUID:
    with engine.begin() as connection:
        return persist_locked(connection, snapshot, result, actor_id)


def generate_draft(
    engine: Engine,
    workspace_id: UUID,
    actor_id: UUID,
    month: date,
    baseline_id: UUID | None = None,
    seconds: float = 10.0,
):
    snapshot = load_snapshot(engine, workspace_id, actor_id, month, baseline_id)
    result = solve(snapshot, seconds=seconds)
    if result.allocations is None:
        return result, None
    return result, persist_draft(engine, snapshot, result, actor_id)


_GENERATION_PERMIT = Lock()
_GENERATION_WORKER = ThreadPoolExecutor(max_workers=1, thread_name_prefix="roster-generation")


async def generate_draft_async(
    engine: Engine,
    workspace_id: UUID,
    actor_id: UUID,
    month: date,
    baseline_id: UUID | None = None,
    seconds: float = 10.0,
):
    """Fail fast on overlapping jobs; a cancelled waiter cannot release a running job."""
    if not _GENERATION_PERMIT.acquire(blocking=False):
        raise SolveBusyError("A scheduling job is already active")

    def run():
        try:
            return generate_draft(engine, workspace_id, actor_id, month, baseline_id, seconds)
        finally:
            _GENERATION_PERMIT.release()

    try:
        future = _GENERATION_WORKER.submit(run)
    except BaseException:
        _GENERATION_PERMIT.release()
        raise
    return await asyncio.shield(asyncio.wrap_future(future))
