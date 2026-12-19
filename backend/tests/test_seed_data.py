"""Credential-free structural and provisioning tests for fictional inputs."""

import datetime as dt
from collections import Counter, defaultdict
from unittest.mock import MagicMock, Mock

import pytest

from app import seed_provisioning
from app.core.database import DatabaseConfigurationError
from app.models import Base
from app.seed_data import FIXTURE_KINDS, build_fixture
from app.seed_provisioning import FixtureConflictError, provision_fixture, provision_in_transaction


@pytest.fixture(params=FIXTURE_KINDS)
def fixture(request):
    return build_fixture(request.param)


def by_id(fixture, table_name):
    return {row["id"]: row for row in fixture.rows[table_name]}


def primary_staffing(fixture):
    employees = by_id(fixture, "employees")
    processes = by_id(fixture, "brand_processes")
    brands = by_id(fixture, "brands")
    result = defaultdict(set)
    for assignment in fixture.rows["assignments"]:
        if not assignment["is_backup"]:
            brand = brands[processes[assignment["brand_process_id"]]["brand_id"]]
            result[brand["name"].split()[0]].add(employees[assignment["employee_id"]]["code"])
    return result


def test_exact_counts_and_distribution(fixture):
    expected = {
        "workspaces": 1,
        "employees": 32,
        "brands": 25,
        "pods": 4,
        "processes": 5,
        "brand_processes": 61,
        "assignments": 72,
        "shifts": 3,
    }
    assert all(len(fixture.rows[name]) == count for name, count in expected.items())
    staffing = primary_staffing(fixture)
    assert len(staffing) == 25
    assert Counter(map(len, staffing.values())) == {1: 20, 2: 3, 3: 2}
    assert staffing["B01"] == {"E01"}
    assert staffing["B07"] == {"E07", "E08"}
    assert staffing["B13"] == {"E14", "E15", "E16"}
    assert staffing["B19"] == {"E22", "E23", "E24"}
    assert staffing["B24"] == {"E29", "E30"}
    assert staffing["B25"] == {"E31", "E32"}
    for brand, employee in (
        (2, 2),
        (8, 9),
        (9, 10),
        (12, 13),
        (14, 17),
        (18, 21),
        (20, 25),
        (23, 28),
    ):
        assert staffing[f"B{brand:02}"] == {f"E{employee:02}"}
    employees = by_id(fixture, "employees")
    assert {p["name"]: employees[p["lead_employee_id"]]["code"] for p in fixture.rows["pods"]} == {
        "North": "E01",
        "Growth": "E09",
        "Retention": "E17",
        "Support": "E25",
    }
    assert sorted(Counter(e["pod_id"] for e in employees.values()).values()) == [8, 8, 8, 8]
    assert all(employees[p["lead_employee_id"]]["pod_id"] == p["id"] for p in fixture.rows["pods"])
    assert {row["code"] for row in fixture.rows["processes"]} == {"CS", "ACC", "NDR", "RET", "OPS"}


def test_all_foreign_keys_and_fixture_scope(fixture):
    for relation in Base.metadata.tables.values():
        rows = fixture.rows.get(relation.name, [])
        assert len({row["id"] for row in rows}) == len(rows)
        for row in rows:
            assert row.get("workspace_id", row["id"]) == fixture.workspace_id
            expected_keys = set(relation.columns.keys()) - {"created_at", "updated_at"}
            assert set(row) == expected_keys
            for foreign_key in relation.foreign_key_constraints:
                values = [row[e.parent.name] for e in foreign_key.elements]
                if any(v is None for v in values):
                    continue
                assert any(
                    all(
                        parent[e.column.name] == value
                        for e, value in zip(foreign_key.elements, values, strict=True)
                    )
                    for parent in fixture.rows[foreign_key.referred_table.name]
                )


def test_capacity_skills_and_backup_eligibility(fixture):
    brand_processes = by_id(fixture, "brand_processes")
    skills = {(r["employee_id"], r["process_id"]) for r in fixture.rows["employee_skills"]}
    employees = by_id(fixture, "employees")
    brands = by_id(fixture, "brands")
    processes = by_id(fixture, "processes")
    primary_points = Counter()
    backups = {}
    for assignment in fixture.rows["assignments"]:
        bp = brand_processes[assignment["brand_process_id"]]
        assert (assignment["employee_id"], bp["process_id"]) in skills
        assert bp["min_allocation"] <= assignment["capacity_points"] <= 100
        if assignment["is_backup"]:
            assert bp["coverage_mode"] == "fractional"
            assert processes[bp["process_id"]]["code"] == "NDR"
            assert assignment["capacity_points"] == 40
            backups[employees[assignment["employee_id"]]["code"]] = brands[bp["brand_id"]][
                "name"
            ].split()[0]
        else:
            if bp["coverage_mode"] == "dedicated":
                assert assignment["capacity_points"] == bp["min_allocation"] == 100
            primary_points[assignment["employee_id"]] += assignment["capacity_points"]
    assert len(backups) == 8
    assert backups["E02"] == "B03"
    assert "B01" not in backups.values()
    assert all(
        primary_points[e["id"]] == (60 if e["code"] in backups else 100) for e in employees.values()
    )


def test_calendar_shift_and_demand_rules(fixture):
    brand_processes = by_id(fixture, "brand_processes")
    brands = by_id(fixture, "brands")
    processes = by_id(fixture, "processes")
    rules_by_process = defaultdict(list)
    inclusive = {1, 3, 6, 9, 12, 15, 18, 21, 24}
    sunday_off = {2, 5, 8, 11, 14, 17, 20, 23}
    for rule in fixture.rows["coverage_rules"]:
        bp = brand_processes[rule["brand_process_id"]]
        brand = int(brands[bp["brand_id"]]["name"][1:3])
        process = processes[bp["process_id"]]["code"]
        assert rule["required_capacity"] > 0 and rule["minimum_headcount"] > 0
        assert 1 <= rule["weekday_mask"] <= 127
        assert (
            dt.date(2026, 12, 1)
            <= rule["effective_from"]
            <= rule["effective_to"]
            <= dt.date(2026, 12, 31)
        )
        assert rule["holiday_policy"] == ("include" if brand in inclusive else "exclude")
        expected_mask = (
            63
            if (
                brand in sunday_off
                or (brand, process) == (7, "ACC")
                or fixture.kind == "intended-feasible"
            )
            else 127
        )
        assert rule["weekday_mask"] == expected_mask
        rules_by_process[(brand, process)].append(rule)
    for rules in rules_by_process.values():
        ordered = sorted(rules, key=lambda r: r["effective_from"])
        assert ordered[0]["effective_from"] == dt.date(2026, 12, 1)
        assert ordered[-1]["effective_to"] == dt.date(2026, 12, 31)
        assert all(
            a["effective_to"] + dt.timedelta(days=1) == b["effective_from"]
            for a, b in zip(ordered[:-1], ordered[1:], strict=True)
        )
    b13 = sorted(rules_by_process[13, "CS"], key=lambda r: r["effective_from"])
    expected = (
        [(200, 2), (300, 3), (200, 2)] if fixture.kind == "intentionally-incomplete" else [(200, 2)]
    )
    assert [(r["required_capacity"], r["minimum_headcount"]) for r in b13] == expected
    assert {r["name"]: (r["start_time"], r["end_time"]) for r in fixture.rows["shifts"]} == {
        "Morning": (dt.time(9), dt.time(18)),
        "Mid": (dt.time(12), dt.time(21)),
        "Evening": (dt.time(14), dt.time(23)),
    }
    assert all(r["timezone"] == "Asia/Kolkata" for r in fixture.rows["shifts"])


def test_leave_comp_off_and_explicit_boundary_context(fixture):
    employees = by_id(fixture, "employees")
    actor = fixture.rows["memberships"][0]
    assert actor["active"] is False and actor["employee_id"] is None
    assert len(fixture.rows["leave_requests"]) == 3
    assert len(fixture.rows["weekly_off_rules"]) == len(fixture.rows["employee_preferences"]) == 32
    boundary = {(r["employee_id"], r["date"]): r for r in fixture.rows["boundary_context"]}
    dates = {dt.date(2026, 11, 30), dt.date(2027, 1, 1), dt.date(2027, 1, 2), dt.date(2027, 1, 3)}
    assert set(boundary) == {(employee, date) for employee in employees for date in dates}
    assert len(boundary) == 128
    holidays = {r["date"] for r in fixture.rows["holidays"]}
    assert dt.date(2026, 12, 25) in holidays
    for leave in fixture.rows["leave_requests"]:
        assert leave["status"] == "approved" and leave["decided_by"] == actor["id"]
        assert leave["start_date"] <= leave["end_date"] and leave["decided_at"].tzinfo
        if leave["type"] == "comp_off":
            source = leave["comp_off_source_date"]
            assert source in holidays and source < leave["start_date"]
            assert employees[leave["employee_id"]]["comp_off_eligible"]
            worked = boundary[leave["employee_id"], source]
            assert worked["state"] == "work" and worked["start_at"] < worked["end_at"]
        if fixture.kind == "intended-feasible":
            assert leave["start_date"].weekday() == 6
    if fixture.kind == "intentionally-incomplete":
        approved = {
            (employees[r["employee_id"]]["code"], r["start_date"], r["end_date"])
            for r in fixture.rows["leave_requests"]
        }
        assert ("E03", dt.date(2026, 12, 10), dt.date(2026, 12, 10)) in approved
        assert ("E14", dt.date(2026, 12, 15), dt.date(2026, 12, 16)) in approved
        fixed = {
            employees[r["employee_id"]]["code"]: r["weekday"]
            for r in fixture.rows["weekly_off_rules"]
        }
        assert fixed["E15"] not in (1, 2) and fixed["E16"] not in (1, 2)


def test_reproducible_no_authenticated_users_or_fake_rosters(fixture):
    assert fixture == build_fixture(fixture.kind)
    other_kind = next(kind for kind in FIXTURE_KINDS if kind != fixture.kind)
    other = build_fixture(other_kind)
    assert {row["id"] for rows in fixture.rows.values() for row in rows}.isdisjoint(
        row["id"] for rows in other.rows.values() for row in rows
    )
    assert all(r["name"].startswith("Fictional Employee") for r in fixture.rows["employees"])
    assert all("Fictional D2C Brand" in r["name"] for r in fixture.rows["brands"])
    assert all(not r["active"] for r in fixture.rows["memberships"])
    assert all(
        not fixture.rows.get(name)
        for name in (
            "rosters",
            "roster_entries",
            "roster_allocations",
            "roster_input_snapshots",
            "conflicts",
        )
    )
    assert (
        len(fixture.rows["audit_logs"]) == 1 and fixture.rows["audit_logs"][0]["actor_id"] is None
    )


@pytest.mark.parametrize("conflict", [False, True])
def test_existing_fixture_verification_read_only(monkeypatch, conflict):
    fixture = build_fixture("intended-feasible")
    connection = MagicMock()
    connection.in_transaction.return_value = True
    monkeypatch.setattr(seed_provisioning, "preflight", Mock())

    def query(statement):
        result = Mock()
        assert statement.is_select
        relation = statement.get_final_froms()[0]
        if len(statement.selected_columns) == 1:
            result.scalar_one_or_none.return_value = fixture.workspace_id
        else:
            rows = [dict(row) for row in fixture.rows.get(relation.name, [])]
            if conflict and relation.name == "employees":
                rows[0]["capacity"] = 99
            result.mappings.return_value = rows
        return result

    connection.execute.side_effect = query
    if conflict:
        with pytest.raises(FixtureConflictError, match="employees"):
            provision_in_transaction(connection, "testing", fixture)
    else:
        assert provision_in_transaction(connection, "testing", fixture) == "unchanged"
    assert all(call.args[0].is_select for call in connection.execute.call_args_list)


@pytest.mark.parametrize(
    ("environment", "database", "settings_environment"),
    [
        ("production", "rosterdesk_dev", "production"),
        ("testing", "rosterdesk_dev", "testing"),
        ("development", "rosterdesk_dev", "testing"),
        ("development", "unrelated_database", "development"),
    ],
)
def test_seed_rejects_wrong_target_before_connecting(
    monkeypatch, environment, database, settings_environment
):
    factory = Mock()
    monkeypatch.setattr(seed_provisioning, "create_migration_engine", factory)
    with pytest.raises(DatabaseConfigurationError):
        provision_fixture(
            Mock(app_env=settings_environment),
            environment,
            database,
            build_fixture("intended-feasible"),
        )
    factory.assert_not_called()


def test_seed_failure_exits_atomic_transaction_and_disposes(monkeypatch):
    engine = MagicMock()
    monkeypatch.setattr(seed_provisioning, "create_migration_engine", Mock(return_value=engine))
    monkeypatch.setattr(
        seed_provisioning,
        "provision_in_transaction",
        Mock(side_effect=FixtureConflictError("synthetic failure")),
    )
    with pytest.raises(FixtureConflictError):
        provision_fixture(
            Mock(app_env="testing"),
            "testing",
            "rosterdesk_test",
            build_fixture("intended-feasible"),
        )
    assert engine.begin.return_value.__exit__.call_args.args[0] is FixtureConflictError
    engine.dispose.assert_called_once()
