"""Opt-in G2-D checks on the dedicated, migrated testing database only."""

import datetime as dt
import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import CheckConstraint, UniqueConstraint, inspect, select, text
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.core.database import create_migration_engine, create_runtime_engine
from app.core.database_verification import local_verification_settings
from app.core.migration_guard import APP_TABLES, INITIAL_REVISION, include_name, include_object
from app.models import Base, Employee

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("ROSTERDESK_RUN_G2D_INTEGRATION") != "1",
        reason="Migrated local testing database checks require explicit G2-D opt-in",
    ),
]


def table(name):
    return Base.metadata.tables[f"rosterdesk.{name}"]


@pytest.fixture(scope="module")
def engines():
    path = os.environ.get("ROSTERDESK_INTEGRATION_ENV_FILE")
    migration = None
    runtime = None
    try:
        settings = local_verification_settings("testing", Path(path) if path else None)
        migration = create_migration_engine(settings)
        runtime = create_runtime_engine(settings)
        for engine, role in (
            (migration, "rosterdesk_test_migrator"),
            (runtime, "rosterdesk_test_app"),
        ):
            with engine.connect() as connection:
                identity = connection.execute(
                    text("SELECT current_database(), current_user, session_user")
                ).one()
                assert tuple(identity) == ("rosterdesk_test", role, role)
        with migration.connect() as connection:
            assert connection.execute(
                text("SELECT version_num FROM rosterdesk.alembic_version")
            ).scalars().all() == [INITIAL_REVISION]
    except (SQLAlchemyError, ValueError, AssertionError):
        if migration is not None:
            migration.dispose()
        if runtime is not None:
            runtime.dispose()
        pytest.fail(
            "Testing migration or credential identity unavailable; "
            "do not run against another target",
            pytrace=False,
        )
    try:
        yield migration, runtime
    finally:
        migration.dispose()
        runtime.dispose()


@pytest.fixture
def owner_tx(engines):
    with engines[0].connect() as connection:
        transaction = connection.begin()
        try:
            yield connection
        finally:
            transaction.rollback()


def insert(connection, table_name, **values):
    identity = values.setdefault("id", uuid4())
    connection.execute(table(table_name).insert().values(**values))
    return identity


def create_workspace(connection):
    workspace = insert(connection, "workspaces", name=f"G2D fixture {uuid4()}")
    actor = insert(
        connection, "memberships", workspace_id=workspace, role="ops_manager", auth_user_id=uuid4()
    )
    return workspace, actor


def draft(connection, workspace, actor):
    pod = insert(connection, "pods", workspace_id=workspace, name="G2D Pod")
    employee = insert(
        connection,
        "employees",
        workspace_id=workspace,
        pod_id=pod,
        code="G2D",
        name="Fictional Employee",
    )
    connection.execute(
        table("pods").update().where(table("pods").c.id == pod).values(lead_employee_id=employee)
    )
    brand = insert(connection, "brands", workspace_id=workspace, pod_id=pod, name="G2D Brand")
    process = insert(connection, "processes", workspace_id=workspace, code="CS", name="Support")
    brand_process = insert(
        connection,
        "brand_processes",
        workspace_id=workspace,
        brand_id=brand,
        process_id=process,
        coverage_mode="fractional",
    )
    shift = insert(
        connection,
        "shifts",
        workspace_id=workspace,
        name="Morning",
        start_time=dt.time(9),
        end_time=dt.time(18),
    )
    roster = new_roster(connection, workspace, 1)
    entry = insert(
        connection,
        "roster_entries",
        workspace_id=workspace,
        roster_id=roster,
        employee_id=employee,
        date=dt.date(2026, 12, 1),
        work_status="work",
    )
    allocation = insert(
        connection,
        "roster_allocations",
        workspace_id=workspace,
        roster_entry_id=entry,
        brand_process_id=brand_process,
        shift_id=shift,
        capacity_points=50,
    )
    conflict = insert(
        connection,
        "conflicts",
        workspace_id=workspace,
        roster_id=roster,
        type="coverage",
        severity="info",
        details={},
    )
    return dict(
        workspace=workspace,
        actor=actor,
        pod=pod,
        employee=employee,
        brand=brand,
        process=process,
        brand_process=brand_process,
        shift=shift,
        roster=roster,
        entry=entry,
        allocation=allocation,
        conflict=conflict,
    )


def new_roster(connection, workspace, revision):
    return insert(
        connection,
        "rosters",
        workspace_id=workspace,
        month=dt.date(2026, 12, 1),
        input_revision=1,
        revision_no=revision,
    )


def publish(connection, workspace, roster, actor, snapshot_no=1):
    r = table("rosters")
    connection.execute(
        r.update()
        .where(r.c.id == roster)
        .values(
            status="published",
            published_at=dt.datetime.now(dt.UTC),
            published_by=actor,
            version=r.c.version + 1,
        )
    )
    snapshot = insert(
        connection,
        "roster_input_snapshots",
        workspace_id=workspace,
        roster_id=roster,
        input_revision=1,
        snapshot_no=snapshot_no,
        purpose="published",
        payload={"fixture": True},
    )
    connection.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    connection.execute(text("SET CONSTRAINTS ALL DEFERRED"))
    return snapshot


def reject(connection, statement, sqlstate):
    with pytest.raises(DBAPIError) as error, connection.begin_nested():
        connection.execute(statement)
    assert error.value.orig.sqlstate == sqlstate


def test_migrated_catalog_matches_models(owner_tx):
    inspector = inspect(owner_tx)
    assert set(inspector.get_table_names(schema="rosterdesk")) == APP_TABLES | {"alembic_version"}
    dialect = owner_tx.dialect
    preparer = dialect.identifier_preparer
    for name in APP_TABLES:
        model = table(name)
        columns = {c["name"]: c for c in inspector.get_columns(name, schema="rosterdesk")}
        assert set(columns) == set(model.columns.keys())
        for column in model.columns:
            actual = columns[column.name]
            assert actual["nullable"] == column.nullable
            assert str(actual["type"].compile(dialect=dialect)) == str(
                column.type.compile(dialect=dialect)
            )
        assert inspector.get_pk_constraint(name, schema="rosterdesk")["constrained_columns"] == [
            "id"
        ]
        foreign_keys = inspector.get_foreign_keys(name, schema="rosterdesk")
        assert {
            (
                tuple(f["constrained_columns"]),
                f["referred_schema"],
                f["referred_table"],
                tuple(f["referred_columns"]),
            )
            for f in foreign_keys
        } == {
            (
                tuple(f.column_keys),
                "rosterdesk",
                f.referred_table.name,
                tuple(e.column.name for e in f.elements),
            )
            for f in model.foreign_key_constraints
        }
        assert all(
            f["options"].get("ondelete") == "RESTRICT"
            and f["options"].get("onupdate") == "RESTRICT"
            for f in foreign_keys
        )
        assert {
            tuple(c["column_names"])
            for c in inspector.get_unique_constraints(name, schema="rosterdesk")
        } == {tuple(c.columns.keys()) for c in model.constraints if isinstance(c, UniqueConstraint)}
        assert {c["name"] for c in inspector.get_check_constraints(name, schema="rosterdesk")} == {
            preparer.truncate_and_render_constraint_name(c.name, _alembic_quote=False)
            for c in model.constraints
            if isinstance(c, CheckConstraint)
        }
        indexes = {
            i["name"]: i
            for i in inspector.get_indexes(name, schema="rosterdesk")
            if not i.get("duplicates_constraint")
        }
        assert set(indexes) == {
            preparer.truncate_and_render_index_name(i.name, _alembic_quote=False)
            for i in model.indexes
        }
        for index in model.indexes:
            reflected = indexes[
                preparer.truncate_and_render_index_name(index.name, _alembic_quote=False)
            ]
            assert reflected["column_names"] == list(index.columns.keys())
            assert reflected["unique"] == index.unique
            assert bool(reflected.get("dialect_options", {}).get("postgresql_where")) == (
                index.dialect_options["postgresql"]["where"] is not None
            )


def test_no_metadata_drift(owner_tx):
    migration_context = MigrationContext.configure(
        owner_tx,
        opts={
            "include_schemas": True,
            "include_name": include_name,
            "include_object": include_object,
            "version_table_schema": "rosterdesk",
            "compare_type": True,
            "compare_server_default": True,
        },
    )
    assert compare_metadata(migration_context, Base.metadata) == []


@pytest.fixture
def fixture_draft(owner_tx):
    workspace, actor = create_workspace(owner_tx)
    return draft(owner_tx, workspace, actor)


@pytest.mark.parametrize(
    ("name", "changes", "sqlstate"),
    [
        ("employees", {"capacity": -1}, "23514"),
        ("employees", {"capacity": 101}, "23514"),
        ("employees", {"version": 0}, "23514"),
        ("employees", {"max_weekly_days": 7}, "23514"),
        ("employees", {"pod_id": None}, "23502"),
        ("rosters", {"input_revision": 0}, "23514"),
        ("rosters", {"status": "invalid"}, "23514"),
        ("roster_allocations", {"capacity_points": 0}, "23514"),
        ("conflicts", {"details": [1]}, "23514"),
        ("workspaces", {"input_revision": 0}, "23514"),
    ],
)
def test_invalid_value_rejection(owner_tx, fixture_draft, name, changes, sqlstate):
    key = {
        "employees": "employee",
        "rosters": "roster",
        "roster_allocations": "allocation",
        "conflicts": "conflict",
        "workspaces": "workspace",
    }[name]
    target = table(name)
    reject(
        owner_tx,
        target.update().where(target.c.id == fixture_draft[key]).values(**changes),
        sqlstate,
    )


def test_duplicate_missing_cross_workspace_and_date_rejection(owner_tx, fixture_draft):
    f = fixture_draft
    employee = table("employees")
    reject(
        owner_tx,
        employee.insert().values(
            id=uuid4(), workspace_id=f["workspace"], pod_id=f["pod"], code="G2D", name="Duplicate"
        ),
        "23505",
    )
    reject(
        owner_tx,
        employee.insert().values(
            id=uuid4(),
            workspace_id=f["workspace"],
            pod_id=uuid4(),
            code="MISSING",
            name="Missing reference",
        ),
        "23503",
    )
    other, _ = create_workspace(owner_tx)
    reject(
        owner_tx,
        employee.insert().values(
            id=uuid4(), workspace_id=other, pod_id=f["pod"], code="CROSS", name="Cross reference"
        ),
        "23503",
    )
    reject(
        owner_tx,
        table("leave_requests")
        .insert()
        .values(
            id=uuid4(),
            workspace_id=f["workspace"],
            employee_id=f["employee"],
            start_date=dt.date(2026, 12, 2),
            end_date=dt.date(2026, 12, 1),
            type="leave",
        ),
        "23514",
    )
    assert owner_tx.execute(
        select(employee.c.code).where(employee.c.workspace_id == f["workspace"])
    ).scalars().all() == ["G2D"]


def test_atomic_failed_savepoint(owner_tx, fixture_draft):
    with pytest.raises(DBAPIError), owner_tx.begin_nested():
        inserted = insert(
            owner_tx,
            "processes",
            workspace_id=fixture_draft["workspace"],
            code="G2D_TEMP",
            name="Temporary",
        )
        insert(
            owner_tx,
            "processes",
            workspace_id=fixture_draft["workspace"],
            code="G2D_TEMP",
            name="Duplicate",
        )
    assert (
        owner_tx.execute(
            select(table("processes").c.id).where(table("processes").c.id == inserted)
        ).scalar_one_or_none()
        is None
    )


def test_publication_history_and_supersession(owner_tx, fixture_draft):
    f = fixture_draft
    generated = insert(
        owner_tx,
        "roster_input_snapshots",
        workspace_id=f["workspace"],
        roster_id=f["roster"],
        input_revision=1,
        snapshot_no=1,
        purpose="generated",
        payload={},
    )
    snapshot = publish(owner_tx, f["workspace"], f["roster"], f["actor"], snapshot_no=2)
    for name, key, changes in (
        ("roster_entries", "entry", {"work_status": "off"}),
        ("roster_allocations", "allocation", {"capacity_points": 20}),
        ("conflicts", "conflict", {"severity": "warning"}),
    ):
        target = table(name)
        reject(owner_tx, target.update().where(target.c.id == f[key]).values(**changes), "23514")
        reject(owner_tx, target.delete().where(target.c.id == f[key]), "23514")
    snapshots = table("roster_input_snapshots")
    for identity in (snapshot, generated):
        reject(
            owner_tx,
            snapshots.update().where(snapshots.c.id == identity).values(payload={"changed": True}),
            "23514",
        )
        reject(owner_tx, snapshots.delete().where(snapshots.c.id == identity), "23514")
    reject(
        owner_tx,
        snapshots.insert().values(
            id=uuid4(),
            workspace_id=f["workspace"],
            roster_id=f["roster"],
            input_revision=1,
            snapshot_no=3,
            purpose="published",
            payload={},
        ),
        "23505",
    )
    r = table("rosters")
    second = new_roster(owner_tx, f["workspace"], 2)
    reject(
        owner_tx,
        r.update()
        .where(r.c.id == second)
        .values(
            status="published",
            published_at=dt.datetime.now(dt.UTC),
            published_by=f["actor"],
            version=r.c.version + 1,
        ),
        "23505",
    )
    owner_tx.execute(
        r.update()
        .where(r.c.id == f["roster"])
        .values(status="superseded", superseded_at=dt.datetime.now(dt.UTC), version=r.c.version + 1)
    )
    publish(owner_tx, f["workspace"], second, f["actor"])
    reject(
        owner_tx,
        table("roster_entries")
        .update()
        .where(table("roster_entries").c.id == f["entry"])
        .values(work_status="off"),
        "23514",
    )
    reject(
        owner_tx, r.update().where(r.c.id == f["roster"]).values(month=dt.date(2027, 1, 1)), "23514"
    )
    assert owner_tx.execute(select(r.c.status).where(r.c.id == second)).scalar_one() == "published"


def test_deferred_publication_requires_snapshot(owner_tx, fixture_draft):
    f = fixture_draft
    r = table("rosters")
    with pytest.raises(DBAPIError) as error, owner_tx.begin_nested():
        owner_tx.execute(
            r.update()
            .where(r.c.id == f["roster"])
            .values(
                status="published",
                published_at=dt.datetime.now(dt.UTC),
                published_by=f["actor"],
                version=r.c.version + 1,
            )
        )
        owner_tx.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    assert error.value.orig.sqlstate == "23514"
    assert owner_tx.execute(select(r.c.status).where(r.c.id == f["roster"])).scalar_one() == "draft"


@pytest.fixture
def runtime_workspace(engines):
    migration, runtime = engines
    # Only the test's uniquely identified workspace and membership are committed.
    with migration.begin() as connection:
        workspace, actor = create_workspace(connection)
    try:
        yield workspace, actor
    finally:
        with migration.begin() as connection:
            connection.execute(
                table("memberships").delete().where(table("memberships").c.id == actor)
            )
            connection.execute(
                table("workspaces").delete().where(table("workspaces").c.id == workspace)
            )
            assert (
                connection.execute(
                    select(table("workspaces").c.id).where(table("workspaces").c.id == workspace)
                ).scalar_one_or_none()
                is None
            )


@pytest.fixture
def runtime_tx(engines, runtime_workspace):
    with engines[1].connect() as connection:
        tx = connection.begin()
        try:
            yield connection
        finally:
            tx.rollback()


def test_runtime_grants_and_owner_boundary(runtime_tx):
    allowed = {
        "workspaces": {"SELECT"},
        "memberships": {"SELECT"},
        "roster_input_snapshots": {"SELECT", "INSERT"},
        "audit_logs": {"SELECT", "INSERT"},
        "conflicts": {"SELECT", "INSERT", "DELETE"},
        "roster_allocations": {"SELECT", "INSERT", "UPDATE", "DELETE"},
        "alembic_version": set(),
    }
    for name in APP_TABLES | {"alembic_version"}:
        privileges = allowed.get(name, {"SELECT", "INSERT", "UPDATE"})
        row = (
            runtime_tx.execute(
                text("""
            SELECT c.relowner <> r.oid AS not_owner,
                   c.relowner = (SELECT oid FROM pg_roles
                                 WHERE rolname = 'rosterdesk_test_migrator') AS owner_matches,
                   NOT pg_has_role(r.oid, c.relowner, 'MEMBER') AS no_owner_membership,
                   NOT (r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR
                        r.rolbypassrls OR r.rolreplication) AS restricted
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace, pg_roles r
            WHERE n.nspname = 'rosterdesk' AND c.relname = :name AND r.rolname = current_user
        """),
                {"name": name},
            )
            .mappings()
            .one()
        )
        assert all(row.values())  # DROP is owner-only; do not issue destructive DROP statements.
        for privilege in (
            "SELECT",
            "INSERT",
            "UPDATE",
            "DELETE",
            "TRUNCATE",
            "REFERENCES",
            "TRIGGER",
        ):
            granted = runtime_tx.execute(
                text("SELECT has_table_privilege(current_user, :table, :priv)"),
                {"table": f"rosterdesk.{name}", "priv": privilege},
            ).scalar_one()
            assert granted is (privilege in privileges)
    functions = (
        runtime_tx.execute(
            text("""
        SELECT p.proname, NOT p.prosecdef AS invoker,
               p.proconfig @> ARRAY['search_path=pg_catalog'] AS safe_path,
               NOT has_function_privilege(current_user, p.oid, 'EXECUTE') AS no_direct_execute
        FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'rosterdesk'
    """)
        )
        .mappings()
        .all()
    )
    assert {row["proname"] for row in functions} == {
        "guard_roster_lifecycle",
        "guard_draft_content",
        "guard_append_only_history",
        "check_publication_snapshot",
    }
    assert all(
        row["invoker"] and row["safe_path"] and row["no_direct_execute"] for row in functions
    )
    triggers = runtime_tx.execute(
        text("""
        SELECT c.relname, t.tgname, t.tgenabled
        FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'rosterdesk' AND NOT t.tgisinternal
    """)
    ).all()
    assert {(row.relname, row.tgname) for row in triggers} == {
        ("rosters", "guard_roster_lifecycle"),
        ("rosters", "check_roster_publication_snapshot"),
        ("roster_entries", "guard_draft_content"),
        ("roster_allocations", "guard_draft_content"),
        ("conflicts", "guard_draft_content"),
        ("roster_input_snapshots", "guard_snapshot_history"),
        ("roster_input_snapshots", "check_snapshot_publication"),
        ("audit_logs", "guard_audit_history"),
    }
    assert all(row.tgenabled == "O" for row in triggers)
    unexpected_acl = runtime_tx.execute(
        text("""
        SELECT EXISTS (
            SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            CROSS JOIN LATERAL aclexplode(coalesce(c.relacl, acldefault('r', c.relowner))) a
            WHERE n.nspname = 'rosterdesk' AND c.relkind = 'r'
              AND a.grantee NOT IN (c.relowner, (SELECT oid FROM pg_roles
                                                WHERE rolname = current_user))
        ) OR EXISTS (
            SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
            CROSS JOIN LATERAL aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a
            WHERE n.nspname = 'rosterdesk' AND a.grantee <> p.proowner
        ) OR EXISTS (
            SELECT 1 FROM pg_default_acl d JOIN pg_roles r ON r.oid = d.defaclrole
            CROSS JOIN LATERAL aclexplode(d.defaclacl) a
            WHERE r.rolname = 'rosterdesk_test_migrator' AND d.defaclobjtype IN ('r','f')
              AND (d.defaclnamespace = 0 OR d.defaclnamespace =
                  (SELECT oid FROM pg_namespace WHERE nspname = 'rosterdesk'))
              AND a.grantee <> d.defaclrole
        )
    """)
    ).scalar_one()
    assert unexpected_acl is False
    for col in ("name", "rest_minutes", "input_revision", "version", "updated_at"):
        assert (
            runtime_tx.execute(
                text(
                    "SELECT has_column_privilege(current_user, "
                    "'rosterdesk.workspaces', :column, 'UPDATE')"
                ),
                {"column": col},
            ).scalar_one()
            is True
        )
    for col in ("id", "active", "is_demo", "expires_at"):
        assert (
            runtime_tx.execute(
                text(
                    "SELECT has_column_privilege(current_user, "
                    "'rosterdesk.workspaces', :column, 'UPDATE')"
                ),
                {"column": col},
            ).scalar_one()
            is False
        )


def test_runtime_allowed_operations_and_protected_ddl(runtime_tx, runtime_workspace):
    workspace, actor = runtime_workspace
    # Truncation is attempted only on an initially empty testing audit table,
    # under a savepoint; no committed data or successful destructive DDL is retained.
    assert runtime_tx.execute(select(table("audit_logs").c.id).limit(1)).first() is None
    f = draft(runtime_tx, workspace, actor)
    audit_id = insert(
        runtime_tx,
        "audit_logs",
        workspace_id=workspace,
        actor_id=actor,
        action="fixture",
        entity_type="roster",
        entity_id=f["roster"],
        request_id=uuid4(),
    )
    reject(
        runtime_tx,
        table("audit_logs")
        .update()
        .where(table("audit_logs").c.id == audit_id)
        .values(action="tamper"),
        "42501",
    )
    reject(
        runtime_tx,
        table("audit_logs").delete().where(table("audit_logs").c.id == audit_id),
        "42501",
    )
    reject(runtime_tx, text("TRUNCATE rosterdesk.audit_logs"), "42501")
    reject(runtime_tx, text("CREATE TABLE rosterdesk.g2d_denied_probe (id integer)"), "42501")
    reject(
        runtime_tx,
        text("ALTER TABLE rosterdesk.audit_logs ADD COLUMN g2d_denied_probe integer"),
        "42501",
    )
    reject(
        runtime_tx,
        text("ALTER TABLE rosterdesk.audit_logs DISABLE TRIGGER guard_audit_history"),
        "42501",
    )
    reject(
        runtime_tx,
        text("UPDATE rosterdesk.alembic_version SET version_num = 'bad' WHERE false"),
        "42501",
    )
    publish(runtime_tx, workspace, f["roster"], actor)
    reject(
        runtime_tx,
        table("roster_allocations")
        .update()
        .where(table("roster_allocations").c.id == f["allocation"])
        .values(capacity_points=20),
        "23514",
    )


def test_owner_cannot_modify_audit_history(owner_tx, fixture_draft):
    f = fixture_draft
    audit = table("audit_logs")
    aid = insert(
        owner_tx,
        "audit_logs",
        workspace_id=f["workspace"],
        actor_id=f["actor"],
        action="fixture",
        entity_type="roster",
        request_id=uuid4(),
    )
    reject(owner_tx, audit.update().where(audit.c.id == aid).values(action="changed"), "23514")
    reject(owner_tx, audit.delete().where(audit.c.id == aid), "23514")


@pytest.fixture
def committed_draft(engines, runtime_workspace):
    migration, runtime = engines
    workspace, actor = runtime_workspace
    with runtime.begin() as connection:
        f = draft(connection, workspace, actor)
        f["second"] = new_roster(connection, workspace, 2)
    try:
        yield f
    finally:
        # Only the isolated test workspace's never-published draft fixture can be removed.
        with migration.begin() as connection:
            assert connection.execute(
                select(table("rosters").c.status).where(
                    table("rosters").c.workspace_id == workspace
                )
            ).scalars().all() == ["draft", "draft"]
            for name in ("roster_input_snapshots", "audit_logs"):
                assert (
                    connection.execute(
                        select(table(name).c.id).where(table(name).c.workspace_id == workspace)
                    ).first()
                    is None
                )
            connection.execute(
                table("pods")
                .update()
                .where(table("pods").c.id == f["pod"])
                .values(lead_employee_id=None)
            )
            for name in (
                "conflicts",
                "roster_allocations",
                "roster_entries",
                "rosters",
                "brand_processes",
                "brands",
                "processes",
                "shifts",
                "employees",
                "pods",
            ):
                target = table(name)
                connection.execute(target.delete().where(target.c.workspace_id == workspace))
                assert (
                    connection.execute(
                        select(target.c.id).where(target.c.workspace_id == workspace)
                    ).first()
                    is None
                )


def test_concurrent_publication_blocks_content_and_duplicate(engines, committed_draft):
    f = committed_draft
    runtime = engines[1]
    with runtime.connect() as first, runtime.connect() as second:
        a, b = first.begin(), second.begin()
        try:
            publish(first, f["workspace"], f["roster"], f["actor"])
            second.execute(text("SET LOCAL lock_timeout = '300ms'"))
            entry = table("roster_entries")
            reject(
                second,
                entry.update().where(entry.c.id == f["entry"]).values(work_status="off"),
                "55P03",
            )
            r = table("rosters")
            reject(
                second,
                r.update()
                .where(r.c.id == f["second"])
                .values(
                    status="published",
                    published_at=dt.datetime.now(dt.UTC),
                    published_by=f["actor"],
                    version=r.c.version + 1,
                ),
                "55P03",
            )
        finally:
            b.rollback()
            a.rollback()


def test_real_optimistic_version_conflict(engines, committed_draft):
    runtime = engines[1]
    with Session(runtime) as first, Session(runtime) as second:
        row_a = first.get(Employee, committed_draft["employee"])
        row_b = second.get(Employee, committed_draft["employee"])
        assert row_a.version == row_b.version
        row_a.capacity = 90
        first.commit()
        row_b.capacity = 80
        with pytest.raises(StaleDataError):
            second.flush()
        second.rollback()
        assert second.get(Employee, committed_draft["employee"]).capacity == 90


def test_g3_runtime_snapshot_persistence_and_staleness(runtime_tx, runtime_workspace):
    from app.scheduling.optimizer import solve
    from app.scheduling.persistence import (
        StaleSnapshotError,
        load_locked,
        persist_locked,
        roster_allocations,
    )

    workspace, actor = runtime_workspace
    f = draft(runtime_tx, workspace, actor)
    insert(
        runtime_tx,
        "employee_skills",
        workspace_id=workspace,
        employee_id=f["employee"],
        process_id=f["process"],
    )
    insert(
        runtime_tx,
        "assignments",
        workspace_id=workspace,
        employee_id=f["employee"],
        brand_process_id=f["brand_process"],
        capacity_points=100,
    )
    insert(
        runtime_tx,
        "coverage_rules",
        workspace_id=workspace,
        brand_process_id=f["brand_process"],
        shift_id=f["shift"],
        weekday_mask=127,
        holiday_policy="include",
        required_capacity=50,
        minimum_headcount=1,
        effective_from=dt.date(2026, 12, 1),
        effective_to=dt.date(2026, 12, 1),
    )
    month = dt.date(2026, 12, 1)
    snapshot = load_locked(runtime_tx, workspace, actor, month)
    result = solve(snapshot)
    assert result.allocations and result.validation.hard_valid
    rid = persist_locked(runtime_tx, snapshot, result, actor)
    assert roster_allocations(runtime_tx, workspace, rid) == result.allocations
    for name, field, expected in (
        ("roster_entries", "roster_id", 31),
        ("roster_input_snapshots", "roster_id", 1),
        ("audit_logs", "entity_id", 1),
    ):
        relation = table(name)
        assert (
            len(
                runtime_tx.execute(
                    select(relation.c.id).where(
                        relation.c.workspace_id == workspace, relation.c[field] == rid
                    )
                ).all()
            )
            == expected
        )
    with pytest.raises(PermissionError):
        load_locked(runtime_tx, workspace, uuid4(), month)
    current = table("workspaces")
    runtime_tx.execute(
        current.update()
        .where(current.c.id == workspace)
        .values(input_revision=current.c.input_revision + 1, version=current.c.version + 1)
    )
    with pytest.raises(StaleSnapshotError):
        persist_locked(runtime_tx, snapshot, result, actor)


def test_g3_runtime_failed_persistence_rolls_back(runtime_tx, runtime_workspace):
    from app.scheduling.optimizer import solve
    from app.scheduling.persistence import load_locked, persist_locked

    workspace, actor = runtime_workspace
    snapshot = load_locked(runtime_tx, workspace, actor, dt.date(2026, 12, 1))
    result = solve(snapshot)
    assert result.allocations == ()
    # A surrounding transaction failure must roll back roster, snapshot and audit.
    with pytest.raises(RuntimeError, match="injected"), runtime_tx.begin_nested():
        persist_locked(runtime_tx, snapshot, result, actor)
        raise RuntimeError("injected")
    for name in ("rosters", "roster_input_snapshots", "audit_logs"):
        relation = table(name)
        assert (
            runtime_tx.execute(
                select(relation.c.id).where(relation.c.workspace_id == workspace)
            ).first()
            is None
        )


def test_g3_stale_after_separate_committed_transaction(engines, runtime_workspace):
    from app.scheduling.optimizer import solve
    from app.scheduling.persistence import StaleSnapshotError, load_snapshot, persist_draft

    workspace, actor = runtime_workspace
    runtime = engines[1]
    snapshot = load_snapshot(runtime, workspace, actor, dt.date(2026, 12, 1))
    result = solve(snapshot)
    relation = table("workspaces")
    # The snapshot transaction is closed, so a separate committed change can proceed.
    with runtime.begin() as connection:
        connection.execute(
            relation.update()
            .where(relation.c.id == workspace)
            .values(input_revision=relation.c.input_revision + 1, version=relation.c.version + 1)
        )
    with pytest.raises(StaleSnapshotError):
        persist_draft(runtime, snapshot, result, actor)
    with runtime.connect() as connection:
        assert (
            connection.execute(
                select(table("rosters").c.id).where(table("rosters").c.workspace_id == workspace)
            ).first()
            is None
        )


def test_g45_authenticated_runtime_workflow(runtime_tx, runtime_workspace):
    from contextlib import contextmanager

    from fastapi.testclient import TestClient

    from app.core.auth import AuthenticationError
    from app.main import create_app

    workspace, actor = runtime_workspace
    membership = table("memberships")
    subject = runtime_tx.execute(
        select(membership.c.auth_user_id).where(membership.c.id == actor)
    ).scalar_one()
    f = draft(runtime_tx, workspace, actor)
    insert(
        runtime_tx,
        "employee_skills",
        workspace_id=workspace,
        employee_id=f["employee"],
        process_id=f["process"],
    )
    insert(
        runtime_tx,
        "assignments",
        workspace_id=workspace,
        employee_id=f["employee"],
        brand_process_id=f["brand_process"],
        capacity_points=100,
    )
    insert(
        runtime_tx,
        "coverage_rules",
        workspace_id=workspace,
        brand_process_id=f["brand_process"],
        shift_id=f["shift"],
        weekday_mask=127,
        holiday_policy="include",
        required_capacity=50,
        minimum_headcount=1,
        effective_from=dt.date(2026, 12, 1),
        effective_to=dt.date(2026, 12, 1),
    )
    for day in (
        dt.date(2026, 11, 30),
        dt.date(2027, 1, 1),
        dt.date(2027, 1, 2),
        dt.date(2027, 1, 3),
    ):
        insert(
            runtime_tx,
            "boundary_context",
            workspace_id=workspace,
            employee_id=f["employee"],
            date=day,
            state="off",
            source="fictional",
        )

    class TransactionEngine:
        @contextmanager
        def connect(self):
            yield runtime_tx

        @contextmanager
        def begin(self):
            with runtime_tx.begin_nested():
                yield runtime_tx

    class Verifier:
        def verify(self, authorization):
            if authorization == "Bearer manager":
                return subject
            if authorization == "Bearer outsider":
                return uuid4()
            raise AuthenticationError("Invalid credentials")

    p = f"/api/v1/workspaces/{workspace}"
    manager = {"Authorization": "Bearer manager"}
    outsider = {"Authorization": "Bearer outsider"}
    with TestClient(create_app(engine=TransactionEngine(), verifier=Verifier())) as client:
        assert client.get(p + "/employees", headers=outsider).status_code == 404
        employees = client.get(p + "/employees", headers=manager)
        assert employees.status_code == 200 and len(employees.json()) == 1
        injection = "Fictional ' OR 1=1 --"
        brand_response = client.post(
            p + "/brands", headers=manager, json={"name": injection, "pod_id": str(f["pod"])}
        )
        assert brand_response.status_code == 200
        assert brand_response.json()["resource"]["name"] == injection
        assert len(client.get(p + "/brands", headers=manager).json()) == 2
        assert (
            client.post(
                p + "/employees",
                headers=manager,
                json={"name": "Injected", "workspace_id": str(uuid4())},
            ).status_code
            == 422
        )
        generated = client.post(
            p + "/rosters/generate", headers=manager, json={"month": "2026-12-01"}
        )
        assert generated.status_code == 200, generated.text
        rid = generated.json()["roster_id"]
        assert generated.json()["publishable"]
        url = p + "/rosters/" + rid
        view = client.get(url, headers=manager).json()
        assert len(view["entries"]) == 31 and len(view["coverage"]) == 1
        version = view["roster"]["version"]
        body = {
            "employee_id": str(f["employee"]),
            "date": "2026-12-01",
            "expected_version": version,
            "allocations": [
                {
                    "brand_process_id": str(f["brand_process"]),
                    "shift_id": str(f["shift"]),
                    "capacity_points": 20,
                }
            ],
        }
        edited = client.post(url + "/edit", headers=manager, json=body)
        assert edited.status_code == 200, edited.text
        assert not edited.json()["publishable"]
        assert (
            client.post(
                url + "/publish", headers=manager, json={"expected_version": version + 1}
            ).status_code
            == 409
        )
        body["expected_version"] = version + 1
        body["allocations"][0]["capacity_points"] = 50
        edited = client.post(url + "/edit", headers=manager, json=body)
        assert edited.status_code == 200, edited.text
        assert edited.json()["publishable"]
        assert client.post(url + "/edit", headers=manager, json=body).status_code == 409
        published = client.post(
            url + "/publish", headers=manager, json={"expected_version": version + 2}
        )
        assert published.status_code == 200, published.text
        assert client.get(url, headers=manager).json()["roster"]["status"] == "published"
        assert client.get(url + "/export", headers=manager).status_code == 200
        assert client.get(url, headers=outsider).status_code == 404
