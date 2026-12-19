"""Deterministic fictional scheduling inputs. No database access or roster generation."""

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Literal
from uuid import NAMESPACE_URL, UUID, uuid5
from zoneinfo import ZoneInfo

from .models import Base

FixtureKind = Literal["intended-feasible", "intentionally-incomplete"]
FIXTURE_KINDS = ("intended-feasible", "intentionally-incomplete")
SEED_NAMESPACE = uuid5(NAMESPACE_URL, "rosterdesk/fictional-inputs/v1")
MONTH_START = dt.date(2026, 12, 1)
MONTH_END = dt.date(2026, 12, 31)
DECEMBER_HOLIDAY = dt.date(2026, 12, 25)
PRIOR_HOLIDAY = dt.date(2026, 11, 30)
BOUNDARY_DATES = (PRIOR_HOLIDAY, dt.date(2027, 1, 1), dt.date(2027, 1, 2), dt.date(2027, 1, 3))
IST = ZoneInfo("Asia/Kolkata")
ALL_DAYS = 127
MONDAY_TO_SATURDAY = 63

PODS = {
    "North": (range(1, 9), range(1, 8), 1),
    "Growth": (range(9, 17), range(8, 14), 9),
    "Retention": (range(17, 25), range(14, 20), 17),
    "Support": (range(25, 33), range(20, 26), 25),
}
PRIMARY_EMPLOYEES = {
    **{number: (number,) for number in range(1, 7)},
    7: (7, 8),
    **{number: (number + 1,) for number in range(8, 13)},
    13: (14, 15, 16),
    **{number: (number + 3,) for number in range(14, 19)},
    19: (22, 23, 24),
    **{number: (number + 5,) for number in range(20, 24)},
    24: (29, 30),
    25: (31, 32),
}
LIGHT_BRANDS = {2, 4, 9, 11, 15, 17, 21, 23}
HOLIDAY_INCLUSIVE = {1, 3, 6, 9, 12, 15, 18, 21, 24}
DAILY_EXCEPT_HOLIDAYS = {4, 7, 10, 13, 16, 19, 22, 25}
SUNDAY_AND_HOLIDAYS_OFF = {2, 5, 8, 11, 14, 17, 20, 23}
PROCESSES = {
    "CS": "Customer Support",
    "ACC": "Abandoned Cart Conversions",
    "NDR": "Non-Delivery Report",
    "RET": "Retention",
    "OPS": "Operations",
}
# Explicit cross-trained primary employees with fractional backup eligibility. None for B01.
BACKUPS = {2: 3, 4: 5, 10: 10, 12: 12, 18: 16, 20: 18, 26: 22, 28: 20}
INSERT_ORDER = (
    "workspaces",
    "pods",
    "employees",
    "memberships",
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
    "audit_logs",
)


@dataclass(frozen=True)
class Fixture:
    kind: FixtureKind
    workspace_id: UUID
    rows: dict[str, list[dict[str, Any]]]


class FixtureBuilder:
    def __init__(self, kind: FixtureKind, namespace: UUID):
        self.kind = kind
        self.namespace = namespace
        self.workspace_id = self.identity("workspaces", "workspace")
        self.rows: dict[str, list[dict[str, Any]]] = {name: [] for name in INSERT_ORDER}

    def identity(self, table_name: str, key: str) -> UUID:
        return uuid5(self.namespace, f"{self.kind}/{table_name}/{key}")

    def add(self, table_name: str, key: str, **values: Any) -> UUID:
        identity = self.identity(table_name, key)
        table = Base.metadata.tables[f"rosterdesk.{table_name}"]
        row = {"id": identity, **values}
        if table_name != "workspaces":
            row["workspace_id"] = self.workspace_id
        for column in table.columns:
            if column.name in row or column.name in {"created_at", "updated_at"}:
                continue
            if column.name == "version":
                row[column.name] = 1
            elif column.name == "active":
                row[column.name] = True
            elif column.nullable:
                row[column.name] = None
            else:
                raise ValueError(f"Missing explicit fixture field: {table_name}.{column.name}")
        self.rows[table_name].append(row)
        return identity


def employee_code(number: int) -> str:
    return f"E{number:02d}"


def brand_code(number: int) -> str:
    return f"B{number:02d}"


def process_plan(brand: int) -> Iterable[tuple[str, int, int, tuple[int, ...], str]]:
    """Process, required capacity, headcount, primary employees and shift."""
    employees = PRIMARY_EMPLOYEES[brand]
    if len(employees) == 1:
        demands = (
            {"CS": 40, "NDR": 20} if brand in LIGHT_BRANDS else {"CS": 50, "NDR": 30, "RET": 20}
        )
        return [(code, capacity, 1, employees, "Morning") for code, capacity in demands.items()]
    if brand in (7, 24):
        return [("CS", 100, 1, employees[:1], "Morning"), ("ACC", 100, 1, employees[1:], "Mid")]
    if brand in (13, 25):
        return [("CS", 200, 2, employees, "Morning")]
    return [
        (code, 100, 1, (employee,), shift)
        for code, employee, shift in zip(
            ("NDR", "RET", "OPS"), employees, ("Morning", "Mid", "Evening"), strict=True
        )
    ]


def calendar_policy(kind: FixtureKind, brand: int, process: str) -> tuple[int, str]:
    mask = MONDAY_TO_SATURDAY if brand in SUNDAY_AND_HOLIDAYS_OFF else ALL_DAYS
    holiday = "include" if brand in HOLIDAY_INCLUSIVE else "exclude"
    if brand == 7 and process == "ACC" or kind == "intended-feasible":
        mask = MONDAY_TO_SATURDAY
    return mask, holiday


def build_fixture(kind: FixtureKind, *, namespace: UUID = SEED_NAMESPACE) -> Fixture:
    if kind not in FIXTURE_KINDS:
        raise ValueError("Unknown fictional fixture")
    b = FixtureBuilder(kind, namespace)
    suffix = "" if namespace == SEED_NAMESPACE else f" {namespace.hex[:12]}"
    b.add(
        "workspaces",
        "workspace",
        name=f"RosterDesk fictional {kind} v1{suffix}",
        is_demo=False,
        input_revision=1,
        rest_minutes=660,
    )
    holiday_workers = {
        employee for brand in HOLIDAY_INCLUSIVE for employee in PRIMARY_EMPLOYEES[brand]
    }
    holiday_workers.update(
        employee for employee, brand in BACKUPS.items() if brand in HOLIDAY_INCLUSIVE
    )
    holiday_workers.add(4)  # Fictional prior holiday work, recorded explicitly at the boundary.

    for pod, (employees, brands, lead) in PODS.items():
        pod_id = b.add(
            "pods", pod, name=pod, lead_employee_id=b.identity("employees", employee_code(lead))
        )
        for employee in employees:
            code = employee_code(employee)
            b.add(
                "employees",
                code,
                pod_id=pod_id,
                name=f"Fictional Employee {employee:02d}",
                code=code,
                capacity=100,
                max_weekly_days=5 if employee == 14 else 6,
                holiday_work_allowed=employee in holiday_workers,
                comp_off_eligible=employee == 4,
            )
        for brand in brands:
            b.add(
                "brands",
                brand_code(brand),
                pod_id=pod_id,
                name=f"{brand_code(brand)} Fictional D2C Brand",
            )

    # Approved leave requires a membership FK for the decision actor. This inert provenance
    # membership is not a Supabase account, and cannot authenticate or receive reviewer access.
    actor = b.add(
        "memberships",
        "inactive-fixture-provenance",
        role="ops_manager",
        active=False,
        auth_user_id=b.identity("memberships", "fictional-non-auth-subject"),
    )
    for code, name in PROCESSES.items():
        b.add("processes", code, code=code, name=name)
    for name, start, end in (("Morning", 9, 18), ("Mid", 12, 21), ("Evening", 14, 23)):
        b.add(
            "shifts",
            name,
            name=name,
            start_time=dt.time(start),
            end_time=dt.time(end),
            timezone="Asia/Kolkata",
        )

    skills: set[tuple[int, str]] = set()
    for brand in sorted(PRIMARY_EMPLOYEES):
        brand_key = brand_code(brand)
        for process, demand, headcount, employees, shift in process_plan(brand):
            key = f"{brand_key}/{process}"
            dedicated = len(PRIMARY_EMPLOYEES[brand]) > 1
            bp_id = b.add(
                "brand_processes",
                key,
                brand_id=b.identity("brands", brand_key),
                process_id=b.identity("processes", process),
                coverage_mode="dedicated" if dedicated else "fractional",
                min_allocation=100 if dedicated else 20,
            )
            for employee in employees:
                skills.add((employee, process))
                b.add(
                    "assignments",
                    f"{employee_code(employee)}/{key}",
                    employee_id=b.identity("employees", employee_code(employee)),
                    brand_process_id=bp_id,
                    capacity_points=100 if dedicated else demand,
                    is_backup=False,
                )
            mask, holiday = calendar_policy(kind, brand, process)
            periods = [(MONTH_START, MONTH_END, demand, headcount)]
            if kind == "intentionally-incomplete" and brand == 13:
                periods = [
                    (MONTH_START, dt.date(2026, 12, 15), 200, 2),
                    (dt.date(2026, 12, 16), dt.date(2026, 12, 16), 300, 3),
                    (dt.date(2026, 12, 17), MONTH_END, 200, 2),
                ]
            for start, end, capacity, minimum in periods:
                b.add(
                    "coverage_rules",
                    f"{key}/{start.isoformat()}",
                    brand_process_id=bp_id,
                    shift_id=b.identity("shifts", shift),
                    weekday_mask=mask,
                    holiday_policy=holiday,
                    required_capacity=capacity,
                    minimum_headcount=minimum,
                    effective_from=start,
                    effective_to=end,
                )
    for employee, target in BACKUPS.items():
        skills.add((employee, "NDR"))
        key = f"{brand_code(target)}/NDR"
        b.add(
            "assignments",
            f"{employee_code(employee)}/{key}",
            employee_id=b.identity("employees", employee_code(employee)),
            brand_process_id=b.identity("brand_processes", key),
            capacity_points=40,
            is_backup=True,
        )
    for employee, process in sorted(skills):
        b.add(
            "employee_skills",
            f"{employee_code(employee)}/{process}",
            employee_id=b.identity("employees", employee_code(employee)),
            process_id=b.identity("processes", process),
        )

    for date, name in (
        (DECEMBER_HOLIDAY, "Fictional December Public Holiday"),
        (PRIOR_HOLIDAY, "Fictional Prior Public Holiday"),
    ):
        b.add("holidays", date.isoformat(), date=date, name=name)
    for employee in range(1, 33):
        code = employee_code(employee)
        employee_id = b.identity("employees", code)
        weekday = {15: 0, 16: 3}.get(employee, 6)
        b.add(
            "weekly_off_rules",
            code,
            employee_id=employee_id,
            weekday=weekday,
            effective_from=PRIOR_HOLIDAY,
            effective_to=BOUNDARY_DATES[-1],
        )
        b.add(
            "employee_preferences",
            code,
            employee_id=employee_id,
            weekday=(weekday + 3) % 7,
            effective_from=MONTH_START,
            effective_to=MONTH_END,
        )
        for date in BOUNDARY_DATES:
            worked = employee == 4 and date == PRIOR_HOLIDAY
            b.add(
                "boundary_context",
                f"{code}/{date}",
                employee_id=employee_id,
                date=date,
                state="work" if worked else "off",
                source="fictional",
                shift_id=b.identity("shifts", "Morning") if worked else None,
                start_at=dt.datetime.combine(date, dt.time(9), IST) if worked else None,
                end_at=dt.datetime.combine(date, dt.time(18), IST) if worked else None,
            )
    for employee, date, capacity in (
        (2, dt.date(2026, 12, 10), 100),
        (10, dt.date(2026, 12, 9), 75),
    ):
        b.add(
            "availability",
            f"{employee_code(employee)}/{date}",
            employee_id=b.identity("employees", employee_code(employee)),
            date=date,
            available_capacity=capacity,
        )

    leave_dates = (
        (
            (3, dt.date(2026, 12, 10), dt.date(2026, 12, 10)),
            (14, dt.date(2026, 12, 15), dt.date(2026, 12, 16)),
        )
        if kind == "intentionally-incomplete"
        else (
            (3, dt.date(2026, 12, 13), dt.date(2026, 12, 13)),
            (14, dt.date(2026, 12, 13), dt.date(2026, 12, 13)),
        )
    )
    decided_at = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)
    for employee, start, end in leave_dates:
        b.add(
            "leave_requests",
            f"{employee_code(employee)}/leave",
            employee_id=b.identity("employees", employee_code(employee)),
            start_date=start,
            end_date=end,
            type="leave",
            status="approved",
            decided_by=actor,
            decided_at=decided_at,
            reason="Fictional approved leave",
        )
    b.add(
        "leave_requests",
        "E04/comp-off",
        employee_id=b.identity("employees", "E04"),
        start_date=dt.date(2026, 12, 27),
        end_date=dt.date(2026, 12, 27),
        type="comp_off",
        status="approved",
        decided_by=actor,
        decided_at=decided_at,
        reason="Fictional prior holiday worked",
        comp_off_source_date=PRIOR_HOLIDAY,
    )
    b.add(
        "audit_logs",
        "bootstrap",
        action="seed_fixture",
        entity_type="workspace",
        entity_id=b.workspace_id,
        request_id=b.identity("audit_logs", "bootstrap-request"),
        after={"fixture": kind, "version": 1},
    )
    return Fixture(kind, b.workspace_id, b.rows)
