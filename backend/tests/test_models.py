"""Offline PostgreSQL metadata checks against the G1/G2-C physical contract."""

import importlib.util
import socket
import sys
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import AddConstraint, CreateIndex, CreateTable

import app.models as models
from app.models import Base

DIALECT = postgresql.dialect()
IMMUTABLE_OR_DERIVED = {"roster_input_snapshots", "audit_logs", "conflicts"}

# Explicit expected domain columns from the approved physical contract.
# Each tuple is (PostgreSQL type, nullable, server default).
EXPECTED_COLUMNS = {
    "pods": {
        "name": ("VARCHAR(120)", False, None),
        "lead_employee_id": ("UUID", True, None),
        "active": ("BOOLEAN", False, "true"),
    },
    "employees": {
        "pod_id": ("UUID", False, None),
        "code": ("VARCHAR(32)", False, None),
        "name": ("VARCHAR(120)", False, None),
        "capacity": ("SMALLINT", False, "100"),
        "max_weekly_days": ("SMALLINT", False, "6"),
        "active": ("BOOLEAN", False, "true"),
        "holiday_work_allowed": ("BOOLEAN", False, "false"),
        "comp_off_eligible": ("BOOLEAN", False, "false"),
    },
    "workspaces": {
        "name": ("VARCHAR(120)", False, None),
        "is_demo": ("BOOLEAN", False, "false"),
        "expires_at": ("TIMESTAMP WITH TIME ZONE", True, None),
        "input_revision": ("BIGINT", False, "1"),
        "rest_minutes": ("SMALLINT", False, "660"),
        "active": ("BOOLEAN", False, "true"),
    },
    "memberships": {
        "auth_user_id": ("UUID", False, None),
        "role": ("VARCHAR(20)", False, None),
        "employee_id": ("UUID", True, None),
        "active": ("BOOLEAN", False, "true"),
    },
    "brands": {
        "pod_id": ("UUID", False, None),
        "name": ("VARCHAR(120)", False, None),
        "active": ("BOOLEAN", False, "true"),
    },
    "processes": {
        "code": ("VARCHAR(32)", False, None),
        "name": ("VARCHAR(120)", False, None),
        "active": ("BOOLEAN", False, "true"),
    },
    "brand_processes": {
        "brand_id": ("UUID", False, None),
        "process_id": ("UUID", False, None),
        "coverage_mode": ("VARCHAR(16)", False, None),
        "min_allocation": ("SMALLINT", False, "20"),
        "active": ("BOOLEAN", False, "true"),
    },
    "employee_skills": {
        "employee_id": ("UUID", False, None),
        "process_id": ("UUID", False, None),
        "active": ("BOOLEAN", False, "true"),
    },
    "assignments": {
        "employee_id": ("UUID", False, None),
        "brand_process_id": ("UUID", False, None),
        "capacity_points": ("SMALLINT", False, "100"),
        "is_backup": ("BOOLEAN", False, "false"),
        "active": ("BOOLEAN", False, "true"),
    },
    "shifts": {
        "name": ("VARCHAR(80)", False, None),
        "start_time": ("TIME WITHOUT TIME ZONE", False, None),
        "end_time": ("TIME WITHOUT TIME ZONE", False, None),
        "timezone": ("VARCHAR(64)", False, "Asia/Kolkata"),
        "active": ("BOOLEAN", False, "true"),
    },
    "coverage_rules": {
        "brand_process_id": ("UUID", False, None),
        "shift_id": ("UUID", False, None),
        "weekday_mask": ("SMALLINT", False, None),
        "holiday_policy": ("VARCHAR(16)", False, None),
        "required_capacity": ("INTEGER", False, None),
        "minimum_headcount": ("INTEGER", False, None),
        "effective_from": ("DATE", False, None),
        "effective_to": ("DATE", True, None),
        "active": ("BOOLEAN", False, "true"),
    },
    "holidays": {
        "date": ("DATE", False, None),
        "name": ("VARCHAR(120)", False, None),
        "active": ("BOOLEAN", False, "true"),
    },
    "availability": {
        "employee_id": ("UUID", False, None),
        "date": ("DATE", False, None),
        "available_capacity": ("SMALLINT", False, None),
        "active": ("BOOLEAN", False, "true"),
    },
    "leave_requests": {
        "employee_id": ("UUID", False, None),
        "start_date": ("DATE", False, None),
        "end_date": ("DATE", False, None),
        "type": ("VARCHAR(16)", False, None),
        "status": ("VARCHAR(16)", False, "pending"),
        "decided_by": ("UUID", True, None),
        "decided_at": ("TIMESTAMP WITH TIME ZONE", True, None),
        "reason": ("VARCHAR(500)", True, None),
        "comp_off_source_date": ("DATE", True, None),
    },
    "weekly_off_rules": {
        "employee_id": ("UUID", False, None),
        "weekday": ("SMALLINT", False, None),
        "effective_from": ("DATE", False, None),
        "effective_to": ("DATE", True, None),
        "active": ("BOOLEAN", False, "true"),
    },
    "employee_preferences": {
        "employee_id": ("UUID", False, None),
        "weekday": ("SMALLINT", False, None),
        "effective_from": ("DATE", False, None),
        "effective_to": ("DATE", True, None),
        "active": ("BOOLEAN", False, "true"),
    },
    "boundary_context": {
        "employee_id": ("UUID", False, None),
        "date": ("DATE", False, None),
        "state": ("VARCHAR(12)", False, None),
        "shift_id": ("UUID", True, None),
        "start_at": ("TIMESTAMP WITH TIME ZONE", True, None),
        "end_at": ("TIMESTAMP WITH TIME ZONE", True, None),
        "source": ("VARCHAR(16)", False, None),
        "active": ("BOOLEAN", False, "true"),
    },
    "rosters": {
        "month": ("DATE", False, None),
        "status": ("VARCHAR(16)", False, "draft"),
        "input_revision": ("BIGINT", False, None),
        "solver_status": ("VARCHAR(16)", True, None),
        "published_at": ("TIMESTAMP WITH TIME ZONE", True, None),
        "published_by": ("UUID", True, None),
        "superseded_at": ("TIMESTAMP WITH TIME ZONE", True, None),
        "coverage_stale": ("BOOLEAN", False, "false"),
        "stale_at": ("TIMESTAMP WITH TIME ZONE", True, None),
        "previous_roster_id": ("UUID", True, None),
        "revision_no": ("INTEGER", False, None),
    },
    "roster_input_snapshots": {
        "roster_id": ("UUID", False, None),
        "input_revision": ("BIGINT", False, None),
        "snapshot_no": ("INTEGER", False, None),
        "schema_version": ("INTEGER", False, "1"),
        "purpose": ("VARCHAR(16)", False, None),
        "payload": ("JSONB", False, None),
        "created_at": ("TIMESTAMP WITH TIME ZONE", False, "now()"),
    },
    "roster_entries": {
        "roster_id": ("UUID", False, None),
        "employee_id": ("UUID", False, None),
        "date": ("DATE", False, None),
        "work_status": ("VARCHAR(16)", False, None),
    },
    "roster_allocations": {
        "roster_entry_id": ("UUID", False, None),
        "brand_process_id": ("UUID", False, None),
        "shift_id": ("UUID", False, None),
        "capacity_points": ("SMALLINT", False, None),
    },
    "conflicts": {
        "roster_id": ("UUID", False, None),
        "date": ("DATE", True, None),
        "type": ("VARCHAR(64)", False, None),
        "severity": ("VARCHAR(16)", False, None),
        "details": ("JSONB", False, None),
        "employee_id": ("UUID", True, None),
        "brand_process_id": ("UUID", True, None),
        "shift_id": ("UUID", True, None),
    },
    "audit_logs": {
        "actor_id": ("UUID", True, None),
        "action": ("VARCHAR(80)", False, None),
        "entity_id": ("UUID", True, None),
        "entity_type": ("VARCHAR(64)", False, None),
        "before": ("JSONB", True, None),
        "after": ("JSONB", True, None),
        "created_at": ("TIMESTAMP WITH TIME ZONE", False, "now()"),
        "request_id": ("UUID", False, None),
    },
}

# Every dependent reference must target the workspace-aware parent key.
EXPECTED_REFERENCES = {
    "pods": {"lead_employee_id": "employees"},
    "employees": {"pod_id": "pods"},
    "workspaces": {},
    "memberships": {"employee_id": "employees"},
    "brands": {"pod_id": "pods"},
    "processes": {},
    "brand_processes": {"brand_id": "brands", "process_id": "processes"},
    "employee_skills": {"employee_id": "employees", "process_id": "processes"},
    "assignments": {"employee_id": "employees", "brand_process_id": "brand_processes"},
    "shifts": {},
    "coverage_rules": {"brand_process_id": "brand_processes", "shift_id": "shifts"},
    "holidays": {},
    "availability": {"employee_id": "employees"},
    "leave_requests": {"employee_id": "employees", "decided_by": "memberships"},
    "weekly_off_rules": {"employee_id": "employees"},
    "employee_preferences": {"employee_id": "employees"},
    "boundary_context": {"employee_id": "employees", "shift_id": "shifts"},
    "rosters": {"published_by": "memberships", "previous_roster_id": "rosters"},
    "roster_input_snapshots": {"roster_id": "rosters"},
    "roster_entries": {"roster_id": "rosters", "employee_id": "employees"},
    "roster_allocations": {
        "roster_entry_id": "roster_entries",
        "brand_process_id": "brand_processes",
        "shift_id": "shifts",
    },
    "conflicts": {
        "roster_id": "rosters",
        "employee_id": "employees",
        "brand_process_id": "brand_processes",
        "shift_id": "shifts",
    },
    "audit_logs": {"actor_id": "memberships"},
}

EXPECTED_UNIQUE = {
    "pods": {("workspace_id", "name")},
    "employees": {("workspace_id", "code")},
    "workspaces": set(),
    "memberships": {("workspace_id", "auth_user_id")},
    "brands": {("workspace_id", "name")},
    "processes": {("workspace_id", "code")},
    "brand_processes": {("workspace_id", "brand_id", "process_id")},
    "employee_skills": {("workspace_id", "employee_id", "process_id")},
    "assignments": {("workspace_id", "employee_id", "brand_process_id")},
    "shifts": {("workspace_id", "name")},
    "coverage_rules": {
        ("workspace_id", "brand_process_id", "shift_id", "effective_from", "weekday_mask")
    },
    "holidays": {("workspace_id", "date")},
    "availability": {("workspace_id", "employee_id", "date")},
    "leave_requests": set(),
    "weekly_off_rules": {("workspace_id", "employee_id", "weekday", "effective_from")},
    "employee_preferences": {("workspace_id", "employee_id", "weekday", "effective_from")},
    "boundary_context": {("workspace_id", "employee_id", "date")},
    "rosters": {("workspace_id", "month", "revision_no")},
    "roster_input_snapshots": {("workspace_id", "roster_id", "snapshot_no")},
    "roster_entries": {("workspace_id", "roster_id", "employee_id", "date")},
    "roster_allocations": {("workspace_id", "roster_entry_id", "brand_process_id", "shift_id")},
    "conflicts": set(),
    "audit_logs": set(),
}

EXPECTED_INDEXES = {
    "pods": {("workspace_id", "lead_employee_id")},
    "employees": {("workspace_id", "pod_id", "active")},
    "workspaces": {("active", "expires_at")},
    "memberships": {("workspace_id", "auth_user_id", "active")},
    "brands": {("workspace_id", "pod_id", "active")},
    "processes": {("workspace_id", "active")},
    "brand_processes": {("workspace_id", "process_id")},
    "employee_skills": {("workspace_id", "process_id")},
    "assignments": {("workspace_id", "brand_process_id", "active")},
    "shifts": {("workspace_id", "active")},
    "coverage_rules": {
        ("workspace_id", "brand_process_id", "shift_id", "effective_from", "effective_to")
    },
    "holidays": {("workspace_id", "date")},
    "availability": {("workspace_id", "date")},
    "leave_requests": {
        ("workspace_id", "employee_id", "start_date", "end_date"),
        ("workspace_id", "status"),
    },
    "weekly_off_rules": {("workspace_id", "employee_id", "effective_from", "effective_to")},
    "employee_preferences": {("workspace_id", "employee_id", "effective_from", "effective_to")},
    "boundary_context": {("workspace_id", "date")},
    "rosters": {("workspace_id", "month", "status")},
    "roster_input_snapshots": {("workspace_id", "roster_id", "input_revision")},
    "roster_entries": {
        ("workspace_id", "roster_id", "date"),
        ("workspace_id", "employee_id", "date"),
    },
    "roster_allocations": {("workspace_id", "brand_process_id", "shift_id")},
    "conflicts": {("workspace_id", "roster_id", "severity", "date")},
    "audit_logs": {("workspace_id", "created_at"), ("workspace_id", "entity_type", "entity_id")},
}

EXPECTED_CHECKS = {
    "pods": {},
    "employees": {
        "capacity_range": "capacity BETWEEN 0 AND 100",
        "weekly_days": "max_weekly_days IN (5,6)",
    },
    "workspaces": {
        "demo_expiry": "is_demo = (expires_at IS NOT NULL)",
        "input_revision_positive": "input_revision >= 1",
        "rest_range": "rest_minutes BETWEEN 0 AND 1440",
    },
    "memberships": {
        "role_valid": "role IN ('ops_manager','pod_lead','employee')",
        "employee_required": "role = 'ops_manager' OR employee_id IS NOT NULL",
    },
    "brands": {},
    "processes": {},
    "brand_processes": {
        "coverage_mode_valid": "coverage_mode IN ('fractional','dedicated')",
        "min_allocation_range": "min_allocation BETWEEN 1 AND 100",
        "dedicated_allocation": "coverage_mode <> 'dedicated' OR min_allocation = 100",
    },
    "employee_skills": {},
    "assignments": {
        "capacity_range": "capacity_points BETWEEN 1 AND 100",
    },
    "shifts": {
        "shift_duration": "start_time <> end_time",
        "timezone_valid": "timezone = 'Asia/Kolkata'",
    },
    "coverage_rules": {
        "weekday_mask_range": "weekday_mask BETWEEN 1 AND 127",
        "holiday_policy_valid": "holiday_policy IN ('include','exclude')",
        "capacity_positive": "required_capacity > 0",
        "headcount_positive": "minimum_headcount > 0",
        "effective_dates": "effective_to IS NULL OR effective_to >= effective_from",
    },
    "holidays": {},
    "availability": {
        "capacity_range": "available_capacity BETWEEN 0 AND 100",
    },
    "leave_requests": {
        "leave_dates": "start_date <= end_date",
        "type_valid": "type IN ('leave','comp_off')",
        "status_valid": "status IN ('pending','approved','rejected','cancelled')",
        "decision_required": (
            "status NOT IN ('approved','rejected') OR "
            "(decided_by IS NOT NULL AND decided_at IS NOT NULL)"
        ),
        "comp_off_source_required": (
            "type <> 'comp_off' OR status <> 'approved' OR comp_off_source_date IS NOT NULL"
        ),
    },
    "weekly_off_rules": {
        "weekday_range": "weekday BETWEEN 0 AND 6",
        "effective_dates": "effective_to IS NULL OR effective_to >= effective_from",
    },
    "employee_preferences": {
        "weekday_range": "weekday BETWEEN 0 AND 6",
        "effective_dates": "effective_to IS NULL OR effective_to >= effective_from",
    },
    "boundary_context": {
        "state_valid": "state IN ('work','off','unknown')",
        "source_valid": "source IN ('fictional','confirmed')",
        "work_interval": (
            "(state = 'work' AND shift_id IS NOT NULL AND start_at IS NOT NULL "
            "AND end_at IS NOT NULL AND end_at > start_at) OR "
            "(state IN ('off','unknown') AND shift_id IS NULL "
            "AND start_at IS NULL AND end_at IS NULL)"
        ),
    },
    "rosters": {
        "month_first_day": "EXTRACT(DAY FROM month) = 1",
        "revision_no_positive": "revision_no >= 1",
        "input_revision_positive": "input_revision >= 1",
        "status_valid": "status IN ('draft','published','superseded','archived')",
        "solver_status_valid": (
            "solver_status IS NULL OR solver_status IN "
            "('OPTIMAL','FEASIBLE','INFEASIBLE','UNKNOWN','MODEL_INVALID')"
        ),
        "publication_required": (
            "status NOT IN ('published','superseded') OR "
            "(published_at IS NOT NULL AND published_by IS NOT NULL)"
        ),
        "superseded_time": "status <> 'superseded' OR superseded_at IS NOT NULL",
        "stale_time": "NOT coverage_stale OR stale_at IS NOT NULL",
    },
    "roster_input_snapshots": {
        "input_revision_positive": "input_revision >= 1",
        "snapshot_no_positive": "snapshot_no >= 1",
        "schema_version_positive": "schema_version >= 1",
        "purpose_valid": "purpose IN ('generated','edited','published')",
        "payload_object": "jsonb_typeof(payload) = 'object'",
    },
    "roster_entries": {
        "work_status_valid": (
            "work_status IN ('work','off','leave','comp_off','holiday','unavailable')"
        ),
    },
    "roster_allocations": {
        "capacity_range": "capacity_points BETWEEN 1 AND 100",
    },
    "conflicts": {
        "severity_valid": "severity IN ('critical','warning','info')",
        "details_object": "jsonb_typeof(details) = 'object'",
    },
    "audit_logs": {
        "before_object": "before IS NULL OR jsonb_typeof(before) = 'object'",
        "after_object": "after IS NULL OR jsonb_typeof(after) = 'object'",
    },
}

PARTIAL_UNIQUE = {
    "memberships": (("workspace_id", "employee_id"), "employee_id IS NOT NULL"),
    "rosters": (("workspace_id", "month"), "status = 'published'"),
    "roster_input_snapshots": (("workspace_id", "roster_id"), "purpose = 'published'"),
}


@pytest.fixture(scope="module", autouse=True)
def configured_mappers():
    configure_mappers()


def table_for(name):
    return Base.metadata.tables[f"rosterdesk.{name}"]


def expected_columns(name):
    columns = {"id": ("UUID", False, None), **EXPECTED_COLUMNS[name]}
    if name != "workspaces":
        columns["workspace_id"] = ("UUID", False, None)
    if name not in IMMUTABLE_OR_DERIVED:
        columns.update(
            version=("BIGINT", False, "1"),
            created_at=("TIMESTAMP WITH TIME ZONE", False, "now()"),
            updated_at=("TIMESTAMP WITH TIME ZONE", False, "now()"),
        )
    return columns


def test_exactly_approved_tables_and_mappers():
    assert set(Base.metadata.tables) == {f"rosterdesk.{name}" for name in EXPECTED_COLUMNS}
    assert len(Base.registry.mappers) == 23
    assert {mapper.local_table.name for mapper in Base.registry.mappers} == set(EXPECTED_COLUMNS)
    assert set(models.__all__) == {
        "Base",
        *(mapper.class_.__name__ for mapper in Base.registry.mappers),
    }


@pytest.mark.parametrize("name", EXPECTED_COLUMNS)
def test_physical_columns(name):
    table = table_for(name)
    expected = expected_columns(name)
    assert set(table.columns.keys()) == set(expected)
    for column in table.columns:
        sql_type, nullable, default = expected[column.name]
        assert str(column.type.compile(dialect=DIALECT)) == sql_type
        assert column.nullable is nullable
        actual_default = str(column.server_default.arg) if column.server_default else None
        assert actual_default == default
    assert tuple(table.primary_key.columns.keys()) == ("id",)
    assert table.c.id.default is not None
    assert isinstance(table.c.id.default.arg(None), UUID)
    assert table.c.id.default.arg(None).version == 4
    assert table.c.id.server_default is None
    assert table.schema == "rosterdesk"


@pytest.mark.parametrize("name", EXPECTED_REFERENCES)
def test_workspace_foreign_keys(name):
    table = table_for(name)
    expected = {
        ("workspace_id", column): (f"rosterdesk.{parent}.workspace_id", f"rosterdesk.{parent}.id")
        for column, parent in EXPECTED_REFERENCES[name].items()
    }
    if name != "workspaces":
        expected[("workspace_id",)] = ("rosterdesk.workspaces.id",)
    actual = {
        tuple(constraint.column_keys): tuple(
            element.target_fullname for element in constraint.elements
        )
        for constraint in table.foreign_key_constraints
    }
    assert actual == expected
    for constraint in table.foreign_key_constraints:
        assert constraint.ondelete == constraint.onupdate == "RESTRICT"
        if len(constraint.column_keys) == 2:
            assert constraint.match == "SIMPLE"


@pytest.mark.parametrize("name", EXPECTED_UNIQUE)
def test_uniqueness_and_index_coverage(name):
    table = table_for(name)
    unique = {tuple(c.columns.keys()) for c in table.constraints if isinstance(c, UniqueConstraint)}
    expected_unique = set(EXPECTED_UNIQUE[name])
    if name != "workspaces":
        expected_unique.add(("workspace_id", "id"))
    assert unique == expected_unique
    indexes = {tuple(index.columns.keys()) for index in table.indexes}
    assert EXPECTED_INDEXES[name] <= indexes
    for fk in table.foreign_key_constraints:
        cols = tuple(fk.column_keys)
        assert any(index[: len(cols)] == cols for index in indexes | unique)
    partial = [i for i in table.indexes if i.dialect_options["postgresql"]["where"] is not None]
    if name in PARTIAL_UNIQUE:
        assert len(partial) == 1
        assert partial[0].unique
        assert (
            tuple(partial[0].columns.keys()),
            str(partial[0].dialect_options["postgresql"]["where"]),
        ) == PARTIAL_UNIQUE[name]
    else:
        assert not partial


@pytest.mark.parametrize("name", EXPECTED_CHECKS)
def test_check_constraints(name):
    table = table_for(name)
    expected = dict(EXPECTED_CHECKS[name])
    if name not in IMMUTABLE_OR_DERIVED:
        expected["positive_version"] = "version >= 1"
    for column, (sql_type, _, _) in expected_columns(name).items():
        if sql_type.startswith("VARCHAR"):
            expected[f"{column}_trimmed"] = (
                f"{column} ~ '[^[:space:]]' AND {column} !~ '^[[:space:]]|[[:space:]]$'"
            )
    actual = {
        c.name.removeprefix(f"ck_{name}_"): str(c.sqltext)
        for c in table.constraints
        if isinstance(c, CheckConstraint)
    }
    assert actual == expected


@pytest.mark.parametrize("name", EXPECTED_COLUMNS)
def test_mapper_relationships_and_versions(name):
    table = table_for(name)
    mapper = next(m for m in Base.registry.mappers if m.local_table is table)
    if name in IMMUTABLE_OR_DERIVED:
        assert mapper.version_id_col is None
    else:
        assert mapper.version_id_col is table.c.version
        assert table.c.updated_at.onupdate is not None
    assert len(mapper.relationships) == len(table.foreign_key_constraints)
    for fk in table.foreign_key_constraints:
        pairs = {(element.parent, element.column) for element in fk.elements}
        assert any(
            set(relation.local_remote_pairs) == pairs
            and relation.viewonly
            and "delete" not in relation.cascade
            for relation in mapper.relationships
        )


def test_circular_and_self_reference_ddl():
    deferred = [
        fk
        for table in Base.metadata.tables.values()
        for fk in table.foreign_key_constraints
        if fk.use_alter
    ]
    assert len(deferred) == 1
    assert deferred[0].table.name == "pods"
    assert tuple(deferred[0].column_keys) == ("workspace_id", "lead_employee_id")
    assert table_for("pods").c.lead_employee_id.nullable
    ddl = str(AddConstraint(deferred[0]).compile(dialect=DIALECT))
    assert "ALTER TABLE rosterdesk.pods" in ddl
    assert "REFERENCES rosterdesk.employees (workspace_id, id)" in ddl
    ordered = [table.name for table in Base.metadata.sorted_tables]
    assert ordered.index("pods") < ordered.index("employees")
    assert models.Roster.previous_roster.property.mapper.class_ is models.Roster


@pytest.mark.parametrize("name", EXPECTED_COLUMNS)
def test_postgresql_ddl_compiles(name):
    table = table_for(name)
    ddl = str(CreateTable(table).compile(dialect=DIALECT))
    assert f"CREATE TABLE rosterdesk.{name}" in ddl
    assert "PRIMARY KEY (id)" in ddl
    for index in table.indexes:
        compiled = str(CreateIndex(index).compile(dialect=DIALECT))
        assert f"rosterdesk.{name}" in compiled
        if index.dialect_options["postgresql"]["where"] is not None:
            assert "WHERE" in compiled and "CREATE UNIQUE INDEX" in compiled


def test_import_is_offline(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("Model registration attempted connectivity or metadata creation")

    monkeypatch.setattr("sqlalchemy.create_engine", blocked)
    monkeypatch.setattr("sqlalchemy.engine.Engine.connect", blocked)
    monkeypatch.setattr("sqlalchemy.MetaData.create_all", blocked)
    monkeypatch.setattr("psycopg.connect", blocked)
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    # Import a fresh package alias so the previously registered production mappers
    # cannot hide an import-time side effect.
    path = Path(models.__file__)
    alias = "_rosterdesk_model_import_probe"
    spec = importlib.util.spec_from_file_location(
        alias, path, submodule_search_locations=[str(path.parent)]
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, alias, module)
    try:
        spec.loader.exec_module(module)
        assert len(module.Base.metadata.tables) == 23
    finally:
        for name in list(sys.modules):
            if name.startswith(alias + "."):
                sys.modules.pop(name, None)
