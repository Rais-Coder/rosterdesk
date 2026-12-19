"""Solver scenarios using the approved fictional input datasets."""

from dataclasses import replace
from datetime import date
from uuid import UUID

import pytest

from app.scheduling.calendar import open_slots
from app.scheduling.domain import Code
from app.scheduling.optimizer import SOLVE_LOCK, SolveBusyError, solve
from app.scheduling.snapshot import fingerprint, snapshot_from_rows
from app.scheduling.validator import backup_candidates, validate
from app.seed_data import MONTH_START, build_fixture


def fixture_snapshot(kind):
    f = build_fixture(kind)
    return f, snapshot_from_rows(f.workspace_id, MONTH_START, f.rows)


@pytest.fixture(scope="module")
def incomplete():
    fixture, snapshot = fixture_snapshot("intentionally-incomplete")
    return fixture, snapshot, solve(snapshot)


def test_feasible_fixture():
    _, snapshot = fixture_snapshot("intended-feasible")
    result = solve(snapshot)
    assert result.allocations is not None
    assert result.validation.publishable
    assert result.objectives[:2] == (0, 0)
    assert result.proven[:2] == ("headcount", "capacity")


def test_incomplete_scenarios(incomplete):
    f, snapshot, result = incomplete
    assert result.allocations is not None and result.validation.hard_valid
    assert not result.validation.publishable
    brands = {r["id"]: r["name"] for r in f.rows["brands"]}
    processes = {r["id"]: r["code"] for r in f.rows["processes"]}
    bp = {
        r["id"]: (brands[r["brand_id"]][:3], processes[r["process_id"]])
        for r in f.rows["brand_processes"]
    }
    conflicts = result.validation.conflicts
    assert any(
        c.code == Code.CAPACITY_SHORTAGE and bp[c.brand_process_id][0] == "B01" for c in conflicts
    )
    assert not any(
        c.code == Code.CAPACITY_SHORTAGE
        and c.day == date(2026, 12, 15)
        and bp[c.brand_process_id][0] == "B13"
        for c in conflicts
    )
    assert any(
        c.code == Code.CAPACITY_SHORTAGE
        and c.day == date(2026, 12, 16)
        and bp[c.brand_process_id][0] == "B13"
        and c.expected == 300
        and c.actual <= 200
        for c in conflicts
    )
    slot = next(
        s
        for s in open_slots(snapshot)
        if s.day == date(2026, 12, 10) and bp[s.brand_process_id] == ("B03", "NDR")
    )
    backup = next(e["id"] for e in f.rows["employees"] if e["code"] == "E02")
    removed = tuple(a for a in result.allocations if a.slot_key != slot.key)
    candidates = backup_candidates(snapshot, removed, slot)
    assert any(c.allocation.employee_id == backup and c.allocation.points >= 30 for c in candidates)
    assert validate(snapshot, result.allocations).hard_valid


def test_fingerprint_and_cross_workspace():
    f, snapshot = fixture_snapshot("intended-feasible")
    assert fingerprint(snapshot) == fingerprint(
        snapshot_from_rows(f.workspace_id, MONTH_START, f.rows)
    )
    assert fingerprint(snapshot) != fingerprint(replace(snapshot, revision=2))
    f.rows["employees"][0]["workspace_id"] = UUID(int=10)
    with pytest.raises(ValueError, match="Cross-workspace"):
        snapshot_from_rows(f.workspace_id, MONTH_START, f.rows)


def test_infeasible_fixed_context():
    _, snapshot = fixture_snapshot("intended-feasible")
    from app.scheduling.calendar import interval
    from app.scheduling.domain import Boundary

    employee = snapshot.employees[0]
    # A fixed two-day boundary schedule with contradictory overlapping intervals.
    from datetime import timedelta

    from app.scheduling.calendar import required_boundary_dates

    days = sorted(required_boundary_dates(snapshot))
    later = days[-2]
    first, end = interval(snapshot.shifts[0], later)
    earlier = later - timedelta(days=1)
    first_earlier, _ = interval(snapshot.shifts[0], earlier)
    boundary = tuple(
        b
        for b in snapshot.boundary
        if not (b.employee_id == employee.id and b.day in (earlier, later))
    )
    boundary += (
        Boundary(employee.id, earlier, "work", first_earlier, first + timedelta(hours=1)),
        Boundary(employee.id, later, "work", first, end),
    )
    result = solve(replace(snapshot, boundary=boundary))
    assert result.status == "INFEASIBLE"
    assert result.allocations is None


def test_tiny_deadline_and_global_permit():
    _, snapshot = fixture_snapshot("intended-feasible")
    result = solve(snapshot, seconds=0.00001)
    assert result.status == "UNKNOWN" and result.allocations is None
    with SOLVE_LOCK, pytest.raises(SolveBusyError):
        solve(snapshot)


def test_async_generation_permit_survives_waiter_cancellation(monkeypatch):
    import asyncio
    from threading import Event

    from app.scheduling import persistence

    started, release, finished = Event(), Event(), Event()

    def generate(*args):
        started.set()
        try:
            assert release.wait(timeout=5)
        finally:
            finished.set()
        return None, None

    monkeypatch.setattr(persistence, "generate_draft", generate)

    async def exercise():
        task = asyncio.create_task(
            persistence.generate_draft_async(None, UUID(int=1), UUID(int=2), MONTH_START)
        )
        try:
            assert await asyncio.to_thread(started.wait, 5)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            with pytest.raises(SolveBusyError):
                await persistence.generate_draft_async(None, UUID(int=1), UUID(int=2), MONTH_START)
        finally:
            release.set()
            assert await asyncio.to_thread(finished.wait, 5)

    asyncio.run(exercise())
