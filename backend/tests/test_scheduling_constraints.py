from dataclasses import replace
from datetime import date, time, timedelta
from uuid import UUID

import pytest

from app.scheduling.calendar import (
    daily_capacity,
    days,
    eligibility,
    interval,
    open_slots,
    required_boundary_dates,
)
from app.scheduling.domain import (
    Absence,
    Allocation,
    Assignment,
    Boundary,
    BrandProcess,
    Code,
    DayCapacity,
    Employee,
    Rule,
    Shift,
    Snapshot,
    WeeklyOff,
)
from app.scheduling.validator import backup_candidates, validate

MONTH = date(2026, 12, 1)
E1, E2, BP, BRAND, PROCESS, SHIFT, OTHER = (UUID(int=i) for i in range(1, 8))


@pytest.fixture
def snapshot():
    value = Snapshot(
        UUID(int=8),
        1,
        MONTH,
        (Employee(E1), Employee(E2)),
        (BrandProcess(BP, BRAND, PROCESS, 20),),
        (Shift(SHIFT, time(9), time(18)),),
        (Assignment(E1, BP, 100), Assignment(E2, BP, 40, backup=True)),
        frozenset({(E1, PROCESS), (E2, PROCESS)}),
        (Rule(BP, SHIFT, MONTH, date(2026, 12, 31), 127, True, 100, 2),),
    )
    return replace(
        value,
        boundary=tuple(
            Boundary(e.id, day, "off")
            for e in value.employees
            for day in required_boundary_dates(value)
        ),
    )


def codes(result):
    return {c.code for c in result.conflicts}


def test_calendar_and_leap_month(snapshot):
    holiday = MONTH + timedelta(days=1)
    value = replace(
        snapshot,
        holidays=frozenset({holiday}),
        rules=(replace(snapshot.rules[0], include_holidays=False, weekday_mask=63),),
    )
    assert holiday not in {s.day for s in open_slots(value)}
    assert all(s.day.weekday() != 6 for s in open_slots(value))
    assert len(days(replace(value, month=date(2028, 2, 1)))) == 29


def test_overlapping_rules_rejected(snapshot):
    value = replace(snapshot, rules=(*snapshot.rules, snapshot.rules[0]))
    assert Code.INVALID_INPUT in codes(validate(value, ()))


def test_pending_leave_and_availability(snapshot):
    e = snapshot.employees[0]
    value = replace(
        snapshot,
        absences=(Absence(E1, MONTH, MONTH, False),),
        availability=(DayCapacity(E1, MONTH, 70),),
    )
    assert daily_capacity(value, e, MONTH) == 70
    assert (
        daily_capacity(replace(value, absences=(Absence(E1, MONTH, MONTH, True),)), e, MONTH) == 0
    )
    assert daily_capacity(replace(value, holidays=frozenset({MONTH})), e, MONTH) == 0


def test_overnight_restriction(snapshot):
    night = Shift(SHIFT, time(22), time(6))
    value = replace(
        snapshot,
        shifts=(night,),
        absences=(Absence(E1, MONTH + timedelta(days=1), MONTH + timedelta(days=1), True),),
    )
    assert interval(night, MONTH)[1].date() == MONTH + timedelta(days=1)
    assert eligibility(value, value.employees[0], open_slots(value)[0]) is None


def test_eligibility_and_minimum(snapshot):
    slot = open_slots(snapshot)[0]
    e = snapshot.employees[0]
    assert eligibility(replace(snapshot, skills=frozenset()), e, slot) is None
    value = replace(
        snapshot,
        assignments=(replace(snapshot.assignments[0], effective_from=MONTH + timedelta(days=1)),),
    )
    assert eligibility(value, e, slot) is None
    value = replace(
        snapshot, assignments=(replace(snapshot.assignments[0], shift_ids=frozenset()),)
    )
    assert eligibility(value, e, slot) is None
    assert Code.INELIGIBLE in codes(validate(snapshot, (Allocation(E1, BP, MONTH, SHIFT, 19),)))


def test_duplicate_and_distinct_headcount(snapshot):
    a = Allocation(E1, BP, MONTH, SHIFT, 100)
    result = validate(snapshot, (a, a))
    assert not result.hard_valid
    assert Code.DUPLICATE_ALLOCATION in codes(result)
    shortage = next(
        c for c in result.conflicts if c.day == MONTH and c.code == Code.HEADCOUNT_SHORTAGE
    )
    assert shortage.actual == 1


def test_weekly_off_and_weekly_limit(snapshot):
    value = replace(snapshot, weekly_offs=(WeeklyOff(E1, MONTH.weekday(), MONTH, None),))
    assert Code.INELIGIBLE in codes(validate(value, (Allocation(E1, BP, MONTH, SHIFT, 20),)))
    work = tuple(Allocation(E1, BP, date(2026, 12, i), SHIFT, 20) for i in range(7, 14))
    assert Code.WEEKLY_LIMIT in codes(validate(snapshot, work))


def test_rest_and_multiple_shift(snapshot):
    evening = Shift(OTHER, time(14), time(23))
    value = replace(
        snapshot,
        shifts=(*snapshot.shifts, evening),
        rules=(*snapshot.rules, replace(snapshot.rules[0], shift_id=OTHER)),
    )
    evening_work = Allocation(E1, BP, MONTH, OTHER, 20)
    assert Code.REST in codes(
        validate(value, (evening_work, Allocation(E1, BP, MONTH + timedelta(days=1), SHIFT, 20)))
    )
    assert Code.MULTIPLE_SHIFTS in codes(
        validate(value, (evening_work, Allocation(E1, BP, MONTH, SHIFT, 20)))
    )


def test_unknown_boundary_and_stale_revision(snapshot):
    result = validate(replace(snapshot, boundary=()), ())
    assert result.hard_valid and not result.publishable
    assert Code.UNKNOWN_BOUNDARY in codes(result)
    assert Code.STALE_INPUT in codes(validate(snapshot, (), 2))


def test_backup_residual_and_no_unqualified_candidate(snapshot):
    slot = open_slots(snapshot)[0]
    existing = (Allocation(E1, BP, MONTH, SHIFT, 70),)
    result = backup_candidates(snapshot, existing, slot)
    assert len(result) == 1
    assert result[0].allocation.points == 30
    assert result[0].remaining_capacity == 70
    assert not backup_candidates(
        replace(snapshot, skills=frozenset({(E1, PROCESS)})), existing, slot
    )


def test_capacity_across_processes(snapshot):
    second = replace(snapshot.brand_processes[0], id=OTHER)
    value = replace(
        snapshot,
        brand_processes=(*snapshot.brand_processes, second),
        assignments=(*snapshot.assignments, Assignment(E1, OTHER, 100)),
        rules=(*snapshot.rules, replace(snapshot.rules[0], brand_process_id=OTHER)),
    )
    assert Code.CAPACITY in codes(
        validate(
            value, (Allocation(E1, BP, MONTH, SHIFT, 60), Allocation(E1, OTHER, MONTH, SHIFT, 60))
        )
    )


def test_lexicographic_headcount_capacity_and_disruption(snapshot):
    from app.scheduling.optimizer import solve

    rule = replace(snapshot.rules[0], effective_to=MONTH)
    baseline = (Allocation(E1, BP, MONTH, SHIFT, 100),)
    value = replace(snapshot, rules=(rule,), baseline=baseline)
    result = solve(value)
    assert result.status == "OPTIMAL"
    assert result.objectives[:4] == (0, 0, 20, 1)
    assert len(result.allocations) == 2
    assert result.validation.publishable
    assert solve(value).allocations == result.allocations


def test_partial_pass_retains_valid_incumbent(snapshot, monkeypatch):
    from ortools.sat.python import cp_model

    from app.scheduling.optimizer import solve

    original = cp_model.CpSolver.solve
    calls = 0

    def solve_once(self, model, *args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            return cp_model.UNKNOWN
        return original(self, model, *args, **kwargs)

    monkeypatch.setattr(cp_model.CpSolver, "solve", solve_once)
    value = replace(snapshot, rules=(replace(snapshot.rules[0], effective_to=MONTH),))
    result = solve(value)
    assert result.status == "UNKNOWN"
    assert result.proven == ("headcount",)
    assert result.allocations is not None
    assert result.validation.hard_valid


def test_model_resource_cap(snapshot):
    from app.scheduling.optimizer import solve

    value = replace(snapshot, employees=tuple(Employee(UUID(int=i)) for i in range(1, 102)))
    with pytest.raises(ValueError, match="resource limit"):
        solve(value)


def test_shared_solver_deadline_reserves_completion_time_and_keeps_incumbent(snapshot, monkeypatch):
    from ortools.sat.python import cp_model

    from app.scheduling import optimizer

    clock = 0.0
    limits = []
    original_minimize = cp_model.CpModel.minimize
    original_solve = cp_model.CpSolver.solve

    def minimize_with_setup_cost(self, objective):
        nonlocal clock
        clock += 0.2
        return original_minimize(self, objective)

    def solve_with_elapsed_cost(self, model, *args, **kwargs):
        nonlocal clock
        limits.append(self.parameters.max_time_in_seconds)
        result = original_solve(self, model, *args, **kwargs)
        clock = 4.0 if len(limits) == 1 else 9.4
        return result

    monkeypatch.setattr(optimizer, "monotonic", lambda: clock)
    monkeypatch.setattr(cp_model.CpModel, "minimize", minimize_with_setup_cost)
    monkeypatch.setattr(cp_model.CpSolver, "solve", solve_with_elapsed_cost)
    value = replace(snapshot, rules=(replace(snapshot.rules[0], effective_to=MONTH),))
    result = optimizer.solve(value, seconds=10)
    # Every stage shares the same 9.5s native-search cutoff; setup costs count.
    assert limits == pytest.approx([9.3, 5.3])
    assert result.status == "UNKNOWN"
    assert result.proven == ("headcount", "capacity")
    assert result.allocations is not None and result.validation.publishable
    assert result.optimization_seconds == pytest.approx(9.6)


def test_solver_records_native_termination_overrun_without_hiding_it(snapshot, monkeypatch):
    from ortools.sat.python import cp_model

    from app.scheduling import optimizer

    clock = 0.0
    original_solve = cp_model.CpSolver.solve

    def slow_native_return(self, model, *args, **kwargs):
        nonlocal clock
        result = original_solve(self, model, *args, **kwargs)
        clock = 10.12
        return result

    monkeypatch.setattr(optimizer, "monotonic", lambda: clock)
    monkeypatch.setattr(cp_model.CpSolver, "solve", slow_native_return)
    value = replace(snapshot, rules=(replace(snapshot.rules[0], effective_to=MONTH),))
    result = optimizer.solve(value, seconds=10)
    assert result.optimization_seconds == pytest.approx(10.12)
    assert result.elapsed >= result.optimization_seconds
    assert result.proven == ("headcount",)
    assert result.allocations is not None and result.validation.hard_valid
