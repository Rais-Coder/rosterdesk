"""Reconstruct coverage and physical constraints directly from allocations."""

from collections import defaultdict
from datetime import date

from .calendar import (
    daily_capacity,
    days,
    eligibility,
    incompatible,
    interval,
    open_slots,
    preferred_off,
    required_boundary_dates,
    shift_capacity,
)
from .domain import Allocation, BackupCandidate, Code, Conflict, Slot, Snapshot, Validation


def validate(
    snapshot: Snapshot, allocations: tuple[Allocation, ...], current_revision: int | None = None
) -> Validation:
    conflicts: list[Conflict] = []

    def add(code: Code, explanation: str, action: str, *, category: str = "hard", **fields) -> None:
        conflicts.append(
            Conflict(
                code,
                category,
                "warning" if category == "preference" else "critical",
                explanation,
                action,
                **fields,
            )
        )

    try:
        slots = {s.key: s for s in open_slots(snapshot)}
    except ValueError as error:
        add(Code.INVALID_INPUT, str(error), "Correct scheduling inputs", category="input")
        return Validation(tuple(conflicts))
    if current_revision is not None and snapshot.revision != current_revision:
        add(
            Code.STALE_INPUT,
            "Input revision changed",
            "Regenerate from current inputs",
            category="input",
            expected=current_revision,
            actual=snapshot.revision,
        )
    employees = {e.id: e for e in snapshot.employees}
    shifts = {s.id: s for s in snapshot.shifts}
    covered = defaultdict(dict)
    daily = defaultdict(list)
    seen = set()
    for a in allocations:
        fields = dict(
            day=a.day,
            employee_id=a.employee_id,
            brand_process_id=a.brand_process_id,
            shift_id=a.shift_id,
        )
        key = a.employee_id, a.slot_key
        if key in seen:
            add(
                Code.DUPLICATE_ALLOCATION,
                "Duplicate employee-slot allocation",
                "Remove duplicate",
                **fields,
            )
            continue
        seen.add(key)
        if a.slot_key not in slots:
            add(
                Code.CLOSED_SLOT,
                "Allocation refers to closed or unknown slot",
                "Remove allocation",
                **fields,
            )
            continue
        employee = employees.get(a.employee_id)
        allowed = eligibility(snapshot, employee, slots[a.slot_key]) if employee else None
        if (
            allowed is None
            or type(a.points) is not int
            or not allowed.minimum <= a.points <= allowed.maximum
        ):
            add(
                Code.INELIGIBLE,
                "Allocation violates eligibility or point bounds",
                "Select eligible allocation",
                **fields,
            )
            continue
        covered[a.slot_key][a.employee_id] = a.points
        daily[a.employee_id, a.day].append(a)

    required = required_boundary_dates(snapshot)
    known = {(b.employee_id, b.day): b for b in snapshot.boundary}
    for employee in snapshot.employees:
        workdays: set[date] = set()
        intervals = []
        for day in sorted(required):
            b = known.get((employee.id, day))
            if b is None or b.state == "unknown":
                add(
                    Code.UNKNOWN_BOUNDARY,
                    "Required adjacent work history is unknown",
                    "Confirm work or off history",
                    category="boundary",
                    employee_id=employee.id,
                    day=day,
                )
        for b in snapshot.boundary:
            if b.employee_id == employee.id and b.day in required and b.state == "work":
                workdays.add(b.day)
                intervals.append((b.start, b.end))
        for day in days(snapshot):
            entries = daily.get((employee.id, day), [])
            if not entries:
                continue
            workdays.add(day)
            used_shifts = {a.shift_id for a in entries}
            fields = dict(employee_id=employee.id, day=day)
            if len(used_shifts) > 1:
                add(
                    Code.MULTIPLE_SHIFTS,
                    "More than one shift on a roster date",
                    "Choose one shift",
                    **fields,
                )
            total = sum(a.points for a in entries)
            cap = daily_capacity(snapshot, employee, day)
            if total > cap:
                add(
                    Code.CAPACITY,
                    "Daily capacity exceeded",
                    "Reduce assigned points",
                    expected=cap,
                    actual=total,
                    **fields,
                )
            for shift_id in used_shifts:
                shift = shifts[shift_id]
                shift_total = sum(a.points for a in entries if a.shift_id == shift_id)
                cap = shift_capacity(snapshot, employee, day, shift)
                if shift_total > cap:
                    add(
                        Code.CAPACITY,
                        "Shift capacity exceeded across touched dates",
                        "Reduce assigned points",
                        expected=cap,
                        actual=shift_total,
                        **fields,
                    )
                intervals.append(interval(shift, day))
            if preferred_off(snapshot, employee, day):
                add(
                    Code.PREFERRED_OFF,
                    "Work on preferred off day",
                    "Review preference tradeoff",
                    category="preference",
                    **fields,
                )
        weeks = defaultdict(int)
        relevant_weeks = {(d.isocalendar().year, d.isocalendar().week) for d in days(snapshot)}
        for day in workdays:
            iso = day.isocalendar()
            weeks[iso.year, iso.week] += 1
        for week, count in weeks.items():
            if week in relevant_weeks and count > employee.max_weekly_days:
                add(
                    Code.WEEKLY_LIMIT,
                    "ISO weekly workday limit exceeded",
                    "Reduce workdays",
                    employee_id=employee.id,
                    day=date.fromisocalendar(*week, 1),
                    expected=employee.max_weekly_days,
                    actual=count,
                )
        intervals.sort()
        for first, second in zip(intervals, intervals[1:], strict=False):
            if incompatible(first, second, snapshot.rest_minutes):
                add(
                    Code.REST,
                    "Shift overlap or insufficient rest",
                    "Change shift or workday",
                    employee_id=employee.id,
                    day=second[0].date(),
                    expected=snapshot.rest_minutes,
                    actual=int((second[0] - first[1]).total_seconds() // 60),
                )

    for slot in slots.values():
        people = covered[slot.key]
        fields = dict(
            day=slot.day,
            brand_process_id=slot.brand_process_id,
            shift_id=slot.shift_id,
            category="coverage",
        )
        if len(people) < slot.headcount:
            add(
                Code.HEADCOUNT_SHORTAGE,
                "Distinct eligible headcount below demand",
                "Find eligible staff",
                expected=slot.headcount,
                actual=len(people),
                **fields,
            )
        points = sum(people.values())
        if points < slot.capacity:
            add(
                Code.CAPACITY_SHORTAGE,
                "Coverage capacity below demand",
                "Find eligible capacity",
                expected=slot.capacity,
                actual=points,
                **fields,
            )
    return Validation(tuple(conflicts))


def backup_candidates(
    snapshot: Snapshot, allocations: tuple[Allocation, ...], slot: Slot
) -> tuple[BackupCandidate, ...]:
    if slot not in open_slots(snapshot) or not validate(snapshot, allocations).hard_valid:
        return ()
    existing = [a for a in allocations if a.slot_key == slot.key]
    shortage = max(0, slot.capacity - sum(a.points for a in existing))
    headcount_gap = len(existing) < slot.headcount
    if not shortage and not headcount_gap:
        return ()
    result = []
    for employee in snapshot.employees:
        allowed = eligibility(snapshot, employee, slot)
        if (
            allowed is None
            or not allowed.backup
            or any(a.employee_id == employee.id for a in existing)
        ):
            continue
        same_day = [a for a in allocations if a.employee_id == employee.id and a.day == slot.day]
        if any(a.shift_id != slot.shift_id for a in same_day):
            continue
        shift = next(s for s in snapshot.shifts if s.id == slot.shift_id)
        residual = shift_capacity(snapshot, employee, slot.day, shift) - sum(
            a.points for a in same_day
        )
        points = min(allowed.maximum, residual, max(allowed.minimum, shortage))
        if points < allowed.minimum:
            continue
        proposal = Allocation(employee.id, slot.brand_process_id, slot.day, slot.shift_id, points)
        checked = validate(snapshot, (*allocations, proposal))
        if checked.hard_valid and not any(
            c.code == Code.UNKNOWN_BOUNDARY and c.employee_id == employee.id
            for c in checked.conflicts
        ):
            result.append(BackupCandidate(proposal, residual - points, headcount_gap))
    return tuple(
        sorted(
            result,
            key=lambda c: (-c.allocation.points, -c.remaining_capacity, c.allocation.employee_id),
        )
    )
