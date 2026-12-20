"""Bounded, sequential lexicographic CP-SAT generation."""

from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
from threading import Lock
from time import monotonic

from ortools.sat.python import cp_model

from .calendar import (
    daily_capacity,
    eligibility,
    incompatible,
    interval,
    open_slots,
    preferred_off,
    required_boundary_dates,
    shift_capacity,
)
from .domain import Allocation, Snapshot, Validation
from .validator import validate

SOLVE_LOCK = Lock()
OBJECTIVES = ("headcount", "capacity", "disruption", "backups", "preferences_fairness")
# Reserve up to 0.5 seconds (5% of the configured budget) for native solver
# termination and complete candidate extraction. Hosted overrun reached 0.113s.
# This is a cooperative cutoff, not a hard process-level wall-clock guarantee.
MAX_COMPLETION_RESERVE_SECONDS = 0.5
COMPLETION_RESERVE_FRACTION = 0.05


class SolveBudgetExpired(RuntimeError):
    """Model preparation consumed the shared budget."""


class SolveBusyError(RuntimeError):
    """Another solve owns the global permit."""


@dataclass(frozen=True, slots=True)
class SolveResult:
    status: str
    allocations: tuple[Allocation, ...] | None
    validation: Validation | None
    proven: tuple[str, ...]
    objectives: tuple[int, ...] | None
    elapsed: float
    variables: int
    constraints: int
    validation_seconds: float
    optimization_seconds: float


def solve(snapshot: Snapshot, *, seconds: float = 10.0) -> SolveResult:
    if not 0 < seconds <= 10:
        raise ValueError("Solve budget must be between zero and ten seconds")
    if not SOLVE_LOCK.acquire(blocking=False):
        raise SolveBusyError("A scheduling job is already active")
    started = monotonic()
    try:
        return _solve(snapshot, seconds, started)
    except SolveBudgetExpired:
        elapsed = monotonic() - started
        return SolveResult("UNKNOWN", None, None, (), None, elapsed, 0, 0, 0, elapsed)
    finally:
        SOLVE_LOCK.release()


def _solve(snapshot: Snapshot, seconds: float, start: float) -> SolveResult:
    deadline = start + seconds
    reserve = min(MAX_COMPLETION_RESERVE_SECONDS, seconds * COMPLETION_RESERVE_FRACTION)
    search_deadline = deadline - reserve

    def checkpoint():
        if monotonic() >= search_deadline:
            raise SolveBudgetExpired

    slots = sorted(open_slots(snapshot), key=lambda s: s.key)
    employees = {e.id: e for e in sorted(snapshot.employees, key=lambda e: e.id)}
    shifts = {s.id: s for s in snapshot.shifts}
    by_process = defaultdict(list)
    for assignment in sorted(snapshot.assignments, key=lambda a: a.employee_id):
        by_process[assignment.brand_process_id].append(assignment.employee_id)
    pairs = []
    for slot in slots:
        checkpoint()
        for employee_id in by_process[slot.brand_process_id]:
            allowed = eligibility(snapshot, employees[employee_id], slot)
            if allowed:
                pairs.append((employee_id, slot, allowed))
                if len(pairs) > 100_000:
                    raise ValueError("Eligible pair limit exceeded")
    # Upper bound before allocating the model, including pairwise rest constraints.
    shift_keys = {(e, s.day, s.shift_id) for e, s, _ in pairs}
    work_keys = {(e, d) for e, d, _ in shift_keys}
    estimate = 5 * len(pairs) + 4 * len(slots) + 5 * len(shift_keys) + 4 * len(work_keys)
    estimate += len(shift_keys) * 5 * len(shifts)
    if snapshot.baseline is not None:
        estimate += len(snapshot.baseline) + 2 * len(pairs)
    if estimate > 500_000:
        raise ValueError("Estimated model complexity exceeds limit")
    checkpoint()
    model = cp_model.CpModel()
    w = {k: model.new_bool_var("") for k in sorted(work_keys)}
    y = {k: model.new_bool_var("") for k in sorted(shift_keys)}
    x = {}
    a = {}
    slot_points = defaultdict(list)
    slot_people = defaultdict(list)
    day_points = defaultdict(list)
    day_people = defaultdict(list)
    shift_points = defaultdict(list)
    shift_people = defaultdict(list)
    backup = []
    for employee_id, slot, allowed in pairs:
        checkpoint()
        key = (employee_id, *slot.key)
        xv = x[key] = model.new_bool_var("")
        av = a[key] = model.new_int_var(0, allowed.maximum, "")
        sk = employee_id, slot.day, slot.shift_id
        dk = employee_id, slot.day
        model.add(av >= allowed.minimum * xv)
        model.add(av <= allowed.maximum * xv)
        model.add(xv <= y[sk])
        slot_points[slot.key].append(av)
        slot_people[slot.key].append(xv)
        day_points[dk].append(av)
        day_people[dk].append(xv)
        shift_points[sk].append(av)
        shift_people[sk].append(xv)
        if allowed.backup:
            backup.append(xv)
    daily_shifts = defaultdict(list)
    employee_shifts = defaultdict(list)
    weeks = defaultdict(list)
    for (e, d, s), variable in y.items():
        checkpoint()
        model.add(variable <= w[e, d])
        model.add(variable <= sum(shift_people[e, d, s]))
        model.add(
            sum(shift_points[e, d, s])
            <= shift_capacity(snapshot, employees[e], d, shifts[s]) * variable
        )
        daily_shifts[e, d].append(variable)
        employee_shifts[e].append((interval(shifts[s], d), variable))
    for (e, d), variable in w.items():
        checkpoint()
        model.add(variable <= sum(day_people[e, d]))
        model.add(sum(day_points[e, d]) <= daily_capacity(snapshot, employees[e], d) * variable)
        model.add(sum(daily_shifts[e, d]) <= 1)
        iso = d.isocalendar()
        weeks[e, iso.year, iso.week].append(variable)
    required = required_boundary_dates(snapshot)
    fixed = defaultdict(list)
    fixed_weeks = defaultdict(int)
    for b in snapshot.boundary:
        checkpoint()
        if b.day in required and b.state == "work":
            fixed[b.employee_id].append((b.start, b.end))
            iso = b.day.isocalendar()
            fixed_weeks[b.employee_id, iso.year, iso.week] += 1
    for key in sorted(set(weeks) | set(fixed_weeks)):
        checkpoint()
        model.add(sum(weeks[key]) + fixed_weeks[key] <= employees[key[0]].max_weekly_days)
    for e in employees:
        checkpoint()
        for first, second in combinations(fixed[e], 2):
            checkpoint()
            if incompatible(first, second, snapshot.rest_minutes):
                model.add_bool_or([])
        ordered = sorted(employee_shifts[e], key=lambda item: item[0])
        for i, (first, var) in enumerate(ordered):
            checkpoint()
            if any(incompatible(first, other, snapshot.rest_minutes) for other in fixed[e]):
                model.add(var == 0)
            for second, other_var in ordered[i + 1 :]:
                if not incompatible(first, second, snapshot.rest_minutes):
                    break
                model.add(var + other_var <= 1)
    headcount = []
    capacity = []
    for slot in slots:
        checkpoint()
        h = model.new_int_var(0, slot.headcount, "")
        u = model.new_int_var(0, slot.capacity, "")
        model.add_max_equality(h, [0, slot.headcount - sum(slot_people[slot.key])])
        model.add_max_equality(u, [0, slot.capacity - sum(slot_points[slot.key])])
        headcount.append(h)
        capacity.append(u)
    disruption = []
    if snapshot.baseline is not None:
        old = {(v.employee_id, *v.slot_key): v.points for v in snapshot.baseline}
        for key in sorted(set(a) | set(old)):
            checkpoint()
            if key in a:
                z = model.new_int_var(0, 100, "")
                model.add_abs_equality(z, a[key] - old.get(key, 0))
                disruption.append(z)
            else:
                disruption.append(old[key])
    fairness = []
    preference = [v for (e, d), v in w.items() if preferred_off(snapshot, employees[e], d)]
    groups = defaultdict(list)
    for e in employees.values():
        checkpoint()
        pattern = tuple(
            sorted(
                (r.weekday, r.start, r.end or snapshot.month, r.preferred)
                for r in snapshot.weekly_offs
                if r.employee_id == e.id
            )
        )
        groups[e.max_weekly_days, pattern].append(e.id)
    for group in groups.values():
        checkpoint()
        counts = []
        for e in group:
            count = model.new_int_var(0, 10, "")
            model.add(count == sum(v for (emp, d), v in w.items() if emp == e and d.weekday() >= 5))
            counts.append(count)
        total = model.new_int_var(0, 10 * len(group), "")
        target = model.new_int_var(0, 10, "")
        model.add(total == sum(counts))
        model.add_division_equality(target, total, len(group))
        for count in counts:
            deviation = model.new_int_var(0, 10, "")
            model.add_abs_equality(deviation, count - target)
            fairness.append(deviation)
    expressions = [
        sum(headcount),
        sum(capacity),
        sum(disruption),
        sum(backup),
        sum(preference + fairness),
    ]
    variables = len(model.proto.variables)
    constraints = len(model.proto.constraints)
    if max(variables, constraints + len(expressions)) > 500_000:
        raise ValueError("Constructed model complexity exceeds limit")
    status = "UNKNOWN"
    proven = []
    candidate = None
    values = None
    for index, (name, objective) in enumerate(zip(OBJECTIVES, expressions, strict=True)):
        if monotonic() >= search_deadline:
            status = "UNKNOWN"
            break
        model.minimize(objective)
        solver = cp_model.CpSolver()
        solver.parameters.num_search_workers = 1
        solver.parameters.random_seed = 42
        # Model changes and solver setup count against the shared wall-clock budget.
        remaining = search_deadline - monotonic()
        if remaining <= 0:
            status = "UNKNOWN"
            break
        solver.parameters.max_time_in_seconds = remaining
        outcome = solver.solve(model)
        status = solver.status_name(outcome)
        if outcome in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            # Extract each value once. Never publish a truncated candidate if
            # native termination or extraction exceeds the reserved interval.
            candidate = tuple(
                Allocation(e, bp, d, s, points)
                for (e, bp, d, s), variable in a.items()
                if (points := solver.value(variable)) > 0
            )
            values = tuple(solver.value(expr) for expr in expressions)
        elif outcome in (cp_model.MODEL_INVALID, cp_model.INFEASIBLE):
            candidate = values = None
        if outcome != cp_model.OPTIMAL:
            break
        proven.append(name)
        if index == len(expressions) - 1:
            break  # No following stage needs a frozen objective or hints.
        if monotonic() >= search_deadline:
            status = "UNKNOWN"
            break
        model.add(objective == values[index])
        model.clear_hints()
        for variable in (*a.values(), *x.values(), *w.values(), *y.values()):
            if monotonic() >= search_deadline:
                break
            model.add_hint(variable, solver.value(variable))
    validation_start = monotonic()
    checked = validate(snapshot, candidate) if candidate is not None else None
    if checked is not None and not checked.hard_valid:
        candidate = None
    end = monotonic()
    return SolveResult(
        status,
        candidate,
        checked,
        tuple(proven),
        values,
        end - start,
        variables,
        constraints,
        end - validation_start,
        validation_start - start,
    )
