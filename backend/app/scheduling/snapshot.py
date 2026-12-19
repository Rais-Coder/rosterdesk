"""Convert workspace-scoped storage rows to immutable scheduling inputs."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, replace
from datetime import date, datetime, time
from hashlib import sha256
from uuid import UUID

from .calendar import required_boundary_dates
from .domain import (
    Absence,
    Assignment,
    Boundary,
    BrandProcess,
    DayCapacity,
    Employee,
    Rule,
    Shift,
    Snapshot,
    WeeklyOff,
)


def snapshot_from_rows(
    workspace_id: UUID, month: date, rows: Mapping[str, Sequence[Mapping]]
) -> Snapshot:
    (workspace,) = rows["workspaces"]
    if workspace["id"] != workspace_id:
        raise ValueError("Workspace mismatch")
    for table, records in rows.items():
        if table != "workspaces" and any(row["workspace_id"] != workspace_id for row in records):
            raise ValueError("Cross-workspace scheduling input")

    def active(table):
        return [r for r in sorted(rows[table], key=lambda r: r["id"]) if r.get("active", True)]

    pods = {r["id"] for r in active("pods")}
    employees = tuple(
        Employee(r["id"], r["capacity"], r["max_weekly_days"], r["holiday_work_allowed"])
        for r in active("employees")
        if r["pod_id"] in pods
    )
    employee_ids = {e.id for e in employees}
    brands = {r["id"] for r in active("brands") if r["pod_id"] in pods}
    processes = {r["id"] for r in active("processes")}
    bp = tuple(
        BrandProcess(
            r["id"],
            r["brand_id"],
            r["process_id"],
            r["min_allocation"],
            r["coverage_mode"] == "dedicated",
        )
        for r in active("brand_processes")
        if r["brand_id"] in brands and r["process_id"] in processes
    )
    bp_ids = {b.id for b in bp}
    shifts = tuple(Shift(r["id"], r["start_time"], r["end_time"]) for r in active("shifts"))
    shift_ids = {s.id for s in shifts}
    result = Snapshot(
        workspace_id,
        workspace["input_revision"],
        month,
        employees,
        bp,
        shifts,
        tuple(
            Assignment(
                r["employee_id"], r["brand_process_id"], r["capacity_points"], r["is_backup"]
            )
            for r in active("assignments")
            if r["employee_id"] in employee_ids and r["brand_process_id"] in bp_ids
        ),
        frozenset(
            (r["employee_id"], r["process_id"])
            for r in active("employee_skills")
            if r["employee_id"] in employee_ids and r["process_id"] in {b.process_id for b in bp}
        ),
        tuple(
            Rule(
                r["brand_process_id"],
                r["shift_id"],
                r["effective_from"],
                r["effective_to"],
                r["weekday_mask"],
                r["holiday_policy"] == "include",
                r["required_capacity"],
                r["minimum_headcount"],
            )
            for r in active("coverage_rules")
            if r["brand_process_id"] in bp_ids and r["shift_id"] in shift_ids
        ),
        frozenset(r["date"] for r in active("holidays")),
        tuple(
            Absence(
                r["employee_id"],
                r["start_date"],
                r["end_date"],
                r["status"] == "approved",
                r["type"] == "comp_off",
            )
            for r in active("leave_requests")
            if r["employee_id"] in employee_ids
        ),
        tuple(
            DayCapacity(r["employee_id"], r["date"], r["available_capacity"])
            for r in active("availability")
            if r["employee_id"] in employee_ids
        ),
        tuple(
            WeeklyOff(
                r["employee_id"], r["weekday"], r["effective_from"], r["effective_to"], preferred
            )
            for table, preferred in (("weekly_off_rules", False), ("employee_preferences", True))
            for r in active(table)
            if r["employee_id"] in employee_ids
        ),
        rest_minutes=workspace["rest_minutes"],
    )
    needed = required_boundary_dates(result)
    return replace(
        result,
        boundary=tuple(
            Boundary(r["employee_id"], r["date"], r["state"], r["start_at"], r["end_at"])
            for r in active("boundary_context")
            if r["employee_id"] in employee_ids and r["date"] in needed
        ),
    )


def json_value(value):
    """Canonical JSON-ready representation, including immutable sets."""

    def default(item):
        if isinstance(item, (date, datetime, time)):
            return item.isoformat()
        if isinstance(item, UUID):
            return str(item)
        if isinstance(item, frozenset):
            return sorted(item)
        raise TypeError("Unsupported snapshot value")

    return json.loads(json.dumps(value, default=default, sort_keys=True))


def fingerprint(snapshot: Snapshot) -> str:
    payload = json.dumps(json_value(asdict(snapshot)), sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode()).hexdigest()
