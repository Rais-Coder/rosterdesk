"""Calendar, availability and eligibility evaluation shared by solver and validator."""

from calendar import monthrange
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from .domain import Eligibility, Employee, Shift, Slot, Snapshot

IST = ZoneInfo("Asia/Kolkata")
DAY = timedelta(days=1)


def days(snapshot: Snapshot) -> tuple[date, ...]:
    return tuple(
        snapshot.month + i * DAY
        for i in range(monthrange(snapshot.month.year, snapshot.month.month)[1])
    )


def interval(shift: Shift, day: date) -> tuple[datetime, datetime]:
    if shift.start == shift.end:
        raise ValueError("Zero-length shift")
    start = datetime.combine(day, shift.start, IST)
    end = datetime.combine(day + (DAY if shift.end < shift.start else timedelta()), shift.end, IST)
    return start, end


def incompatible(
    first: tuple[datetime, datetime], second: tuple[datetime, datetime], rest: int
) -> bool:
    earlier, later = sorted((first, second))
    return later[0] - earlier[1] < timedelta(minutes=rest)


def effective(day: date, start: date | None, end: date | None) -> bool:
    return (start is None or start <= day) and (end is None or day <= end)


def preferred_off(snapshot: Snapshot, employee: Employee, day: date) -> bool:
    return any(
        rule.employee_id == employee.id
        and rule.preferred
        and rule.weekday == day.weekday()
        and effective(day, rule.start, rule.end)
        for rule in snapshot.weekly_offs
    )


def daily_capacity(snapshot: Snapshot, employee: Employee, day: date) -> int:
    if day in snapshot.holidays and not employee.holiday_work_allowed:
        return 0
    if any(
        a.employee_id == employee.id and a.approved and a.start <= day <= a.end
        for a in snapshot.absences
    ):
        return 0
    if any(
        r.employee_id == employee.id
        and not r.preferred
        and r.weekday == day.weekday()
        and effective(day, r.start, r.end)
        for r in snapshot.weekly_offs
    ):
        return 0
    return min(
        [
            employee.capacity,
            *(
                a.capacity
                for a in snapshot.availability
                if a.employee_id == employee.id and a.day == day
            ),
        ]
    )


def shift_capacity(snapshot: Snapshot, employee: Employee, day: date, shift: Shift) -> int:
    start, end = interval(shift, day)
    # An interval ending exactly at midnight contains no time on the next date.
    last = (end - timedelta(microseconds=1)).date()
    return min(
        daily_capacity(snapshot, employee, start.date()), daily_capacity(snapshot, employee, last)
    )


def validate_input(snapshot: Snapshot) -> None:
    if snapshot.month.day != 1 or snapshot.revision < 1 or not 0 <= snapshot.rest_minutes <= 1440:
        raise ValueError("Invalid month, revision or rest policy")
    employees = {e.id for e in snapshot.employees}
    processes = {p.id: p for p in snapshot.brand_processes}
    shifts = {s.id for s in snapshot.shifts}
    if (
        len(employees) != len(snapshot.employees)
        or len(processes) != len(snapshot.brand_processes)
        or len(shifts) != len(snapshot.shifts)
    ):
        raise ValueError("Duplicate resource")
    if (
        len(employees) > 100
        or len(shifts) > 10
        or len({p.brand_id for p in processes.values()}) > 100
        or len({p.process_id for p in processes.values()}) > 20
    ):
        raise ValueError("Scheduling resource limit exceeded")
    if any(
        not 0 <= e.capacity <= 100 or e.max_weekly_days not in (5, 6) for e in snapshot.employees
    ):
        raise ValueError("Invalid employee capacity or weekly limit")
    if any(
        not 1 <= p.minimum <= 100 or (p.dedicated and p.minimum != 100) for p in processes.values()
    ):
        raise ValueError("Invalid allocation minimum")
    if any(s.start == s.end or s.start.tzinfo or s.end.tzinfo for s in snapshot.shifts):
        raise ValueError("Invalid shift interval")
    if snapshot.baseline is not None:
        keys = {(a.employee_id, a.slot_key) for a in snapshot.baseline}
        if (
            len(keys) != len(snapshot.baseline)
            or len(keys) > 100_000
            or any(type(a.points) is not int or not 1 <= a.points <= 100 for a in snapshot.baseline)
        ):
            raise ValueError("Invalid baseline allocation")
    pairs = set()
    for a in snapshot.assignments:
        key = (a.employee_id, a.brand_process_id)
        if (
            key in pairs
            or a.employee_id not in employees
            or a.brand_process_id not in processes
            or not 1 <= a.capacity <= 100
            or (a.shift_ids is not None and not a.shift_ids <= shifts)
            or (a.effective_from and a.effective_to and a.effective_from > a.effective_to)
        ):
            raise ValueError("Invalid or duplicate assignment")
        pairs.add(key)
    if any(
        e not in employees or p not in {bp.process_id for bp in processes.values()}
        for e, p in snapshot.skills
    ):
        raise ValueError("Invalid skill reference")
    for r in snapshot.rules:
        if (
            r.brand_process_id not in processes
            or r.shift_id not in shifts
            or not 1 <= r.weekday_mask <= 127
            or not 1 <= r.capacity <= 2**31 - 1
            or not 1 <= r.headcount <= 2**31 - 1
            or (r.effective_to and r.effective_to < r.effective_from)
        ):
            raise ValueError("Invalid coverage rule")
    grouped = {}
    for r in snapshot.rules:
        grouped.setdefault((r.brand_process_id, r.shift_id), []).append(r)
    for rules in grouped.values():
        for weekday in range(7):
            previous_end = None
            for rule in sorted(
                (r for r in rules if r.weekday_mask & (1 << weekday)),
                key=lambda r: r.effective_from,
            ):
                if previous_end is not None and rule.effective_from <= previous_end:
                    raise ValueError("Overlapping coverage rules")
                previous_end = rule.effective_to or date.max
    if any(a.employee_id not in employees or a.start > a.end for a in snapshot.absences):
        raise ValueError("Invalid absence")
    if any(
        a.employee_id not in employees or not 0 <= a.capacity <= 100 for a in snapshot.availability
    ):
        raise ValueError("Invalid availability")
    if any(
        r.employee_id not in employees or not 0 <= r.weekday <= 6 or (r.end and r.end < r.start)
        for r in snapshot.weekly_offs
    ):
        raise ValueError("Invalid weekly off")
    seen = set()
    for b in snapshot.boundary:
        key = b.employee_id, b.day
        if (
            key in seen
            or b.employee_id not in employees
            or b.day in days(snapshot)
            or b.state not in {"work", "off", "unknown"}
        ):
            raise ValueError("Invalid boundary record")
        if b.state == "work":
            if (
                b.start is None
                or b.end is None
                or b.start.utcoffset() is None
                or b.end.utcoffset() is None
                or b.start >= b.end
                or b.start.astimezone(IST).date() != b.day
            ):
                raise ValueError("Invalid boundary interval")
        elif b.start is not None or b.end is not None:
            raise ValueError("Nonwork boundary has interval")
        seen.add(key)


def open_slots(snapshot: Snapshot) -> tuple[Slot, ...]:
    validate_input(snapshot)
    slots = []
    for day in days(snapshot):
        for rule in snapshot.rules:
            if (
                effective(day, rule.effective_from, rule.effective_to)
                and rule.weekday_mask & (1 << day.weekday())
                and (day not in snapshot.holidays or rule.include_holidays)
            ):
                slots.append(
                    Slot(rule.brand_process_id, day, rule.shift_id, rule.capacity, rule.headcount)
                )
                if len(slots) > 50_000:
                    raise ValueError("Open slot limit exceeded")
    return tuple(slots)


def eligibility(snapshot: Snapshot, employee: Employee, slot: Slot) -> Eligibility | None:
    bp = next((p for p in snapshot.brand_processes if p.id == slot.brand_process_id), None)
    shift = next((s for s in snapshot.shifts if s.id == slot.shift_id), None)
    if bp is None or shift is None or (employee.id, bp.process_id) not in snapshot.skills:
        return None
    assignment = next(
        (
            a
            for a in snapshot.assignments
            if a.employee_id == employee.id and a.brand_process_id == bp.id
        ),
        None,
    )
    if assignment is None or not effective(
        slot.day, assignment.effective_from, assignment.effective_to
    ):
        return None
    if assignment.shift_ids is not None and slot.shift_id not in assignment.shift_ids:
        return None
    maximum = min(assignment.capacity, shift_capacity(snapshot, employee, slot.day, shift))
    return Eligibility(bp.minimum, maximum, assignment.backup) if maximum >= bp.minimum else None


def required_boundary_dates(snapshot: Snapshot) -> frozenset[date]:
    first, last = days(snapshot)[0], days(snapshot)[-1]
    required = {first - i * DAY for i in range(1, first.weekday() + 1)}
    required.update(last + i * DAY for i in range(1, 7 - last.weekday()))
    for edge, direction in ((first, -1), (last, 1)):
        for offset in (1, 2):
            outside = edge + direction * offset * DAY
            if any(
                incompatible(interval(a, edge), interval(b, outside), snapshot.rest_minutes)
                for a in snapshot.shifts
                for b in snapshot.shifts
            ):
                required.add(outside)
    return frozenset(required)
