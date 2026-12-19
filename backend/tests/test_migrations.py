"""Offline DDL review and migration target controls; no database credentials."""

import re
from importlib import import_module
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import AddConstraint, CreateIndex, CreateTable

from app.core.database import DatabaseConfigurationError
from app.core.migration_guard import APP_TABLES, preflight, validate_target
from app.models import Base

from .test_postgresql_integrity import insert

ROOT = Path(__file__).resolve().parents[2]
REVISION = import_module("backend.migrations.versions.20261218_01_initial")


def test_insert_helper_accepts_name_column_without_connecting():
    connection = Mock()
    identity = insert(connection, "workspaces", name="Fictional fixture")
    connection.execute.assert_called_once()
    statement = connection.execute.call_args.args[0]
    assert statement.table.fullname == "rosterdesk.workspaces"
    parameters = statement.compile(dialect=postgresql.dialect()).params
    assert parameters["id"] == identity
    assert parameters["name"] == "Fictional fixture"


@pytest.fixture(scope="module")
def upgrade_sql():
    output = StringIO()
    config = Config(str(ROOT / "backend/alembic.ini"), output_buffer=output)
    config.cmd_opts = SimpleNamespace(x=["environment=testing", "database=rosterdesk_test"])
    command.upgrade(config, "head", sql=True)
    return "\n".join(line.rstrip() for line in output.getvalue().splitlines()).rstrip() + "\n"


def ddl_lines(statement):
    return {
        " ".join(line.strip().rstrip(",;").split())
        for line in statement.splitlines()
        if line.strip()
    }


def test_review_artifact_matches_current_revision(upgrade_sql):
    assert (ROOT / "backend/migrations/initial-review.sql").read_text(
        encoding="utf-8"
    ) == upgrade_sql
    assert upgrade_sql.startswith("BEGIN;")
    assert upgrade_sql.rstrip().endswith("COMMIT;")
    assert upgrade_sql.index("DO $$") < upgrade_sql.index("CREATE TABLE rosterdesk.alembic_version")
    assert "INSERT INTO rosterdesk.alembic_version" in upgrade_sql
    assert not re.search(r"(?m)^\s*(DROP|TRUNCATE|CREATE SCHEMA|CREATE EXTENSION)\b", upgrade_sql)


@pytest.mark.parametrize("name", sorted(APP_TABLES))
def test_frozen_table_ddl_matches_model(upgrade_sql, name):
    table = Base.metadata.tables[f"rosterdesk.{name}"]
    match = re.search(rf"CREATE TABLE rosterdesk\.{name} \(\n.*?\n\);", upgrade_sql, re.S)
    assert match is not None
    assert ddl_lines(match.group()) == ddl_lines(
        str(CreateTable(table).compile(dialect=postgresql.dialect()))
    )
    for index in table.indexes:
        assert (
            str(CreateIndex(index).compile(dialect=postgresql.dialect())).strip() + ";"
            in upgrade_sql
        )


def test_table_order_and_circular_fk(upgrade_sql):
    created = re.findall(r"(?m)^CREATE TABLE rosterdesk\.(\w+)", upgrade_sql)
    assert len(created) == 24 and set(created) == APP_TABLES | {"alembic_version"}
    for table in Base.metadata.tables.values():
        for foreign_key in table.foreign_key_constraints:
            parent = foreign_key.referred_table.name
            if foreign_key.use_alter:
                ddl = str(AddConstraint(foreign_key).compile(dialect=postgresql.dialect())) + ";"
                assert ddl in upgrade_sql
                assert upgrade_sql.index(ddl) > upgrade_sql.index(
                    f"CREATE TABLE rosterdesk.{parent} ("
                )
            elif parent != table.name:
                assert created.index(parent) < created.index(table.name)
    assert len(re.findall(r"(?m)^CREATE (?:UNIQUE )?INDEX ", upgrade_sql)) == 39


def test_explicit_grants_and_history_triggers(upgrade_sql):
    assert set(REVISION.RUNTIME_GRANTS) == APP_TABLES
    for table, privileges in REVISION.RUNTIME_GRANTS.items():
        assert (
            f"GRANT {privileges} ON TABLE rosterdesk.{table} TO rosterdesk_test_app;" in upgrade_sql
        )
        assert (
            f"REVOKE ALL ON TABLE rosterdesk.{table} FROM PUBLIC, rosterdesk_test_app;"
            in upgrade_sql
        )
    assert REVISION.RUNTIME_GRANTS["audit_logs"] == "SELECT, INSERT"
    assert REVISION.RUNTIME_GRANTS["roster_input_snapshots"] == "SELECT, INSERT"
    assert "GRANT ALL" not in upgrade_sql and "SECURITY DEFINER" not in upgrade_sql
    assert "GRANT UPDATE (name, rest_minutes, input_revision, version, updated_at)" in upgrade_sql
    assert (
        "REVOKE ALL ON TABLE rosterdesk.alembic_version FROM PUBLIC, rosterdesk_test_app"
        in upgrade_sql
    )
    assert upgrade_sql.count("LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog") == 4
    assert upgrade_sql.count("CREATE TRIGGER ") == 6
    assert upgrade_sql.count("CREATE CONSTRAINT TRIGGER ") == 2
    assert upgrade_sql.count("DEFERRABLE INITIALLY DEFERRED") == 2
    assert "FOR UPDATE" in upgrade_sql and "History is append-only" in upgrade_sql


@pytest.mark.parametrize(
    ("environment", "database"),
    [
        (None, None),
        ("testing", "rosterdesk_dev"),
        ("development", "rosterdesk_test"),
        ("production", "rosterdesk_test"),
        ("testing", "unrelated_database"),
    ],
)
def test_migration_target_rejects_unsafe_selection(environment, database):
    with pytest.raises(DatabaseConfigurationError):
        validate_target(environment, database)


@pytest.mark.parametrize(
    "environment,database",
    [
        ("development", "rosterdesk_dev"),
        ("testing", "rosterdesk_test"),
    ],
)
def test_approved_migration_target(environment, database):
    assert validate_target(environment, database) == environment


def test_offline_generation_never_connects(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("Offline DDL generation attempted a database connection")

    monkeypatch.setattr("psycopg.connect", blocked)
    monkeypatch.setattr("sqlalchemy.engine.Engine.connect", blocked)
    output = StringIO()
    config = Config(str(ROOT / "backend/alembic.ini"), output_buffer=output)
    config.cmd_opts = SimpleNamespace(x=["environment=development", "database=rosterdesk_dev"])
    command.upgrade(config, "head", sql=True)
    sql = output.getvalue()
    assert "current_database() <> 'rosterdesk_dev'" in sql
    assert "current_user <> 'rosterdesk_migrator'" in sql
    assert "pg_database d JOIN pg_roles r ON r.oid = d.datdba" in sql
    assert "GRANT SELECT ON TABLE rosterdesk.workspaces TO rosterdesk_app" in sql
    assert "rosterdesk_test_app" not in sql


@pytest.mark.parametrize("state", [None, {"database_matches": False}, {"role_matches": False}])
def test_preflight_rejects_invalid_identity(state):
    connection = Mock()
    connection.execute.return_value.mappings.return_value.one_or_none.return_value = state
    with pytest.raises(DatabaseConfigurationError, match="identity"):
        preflight(connection, "testing", "upgrade")


def test_preflight_rejects_existing_objects():
    connection = Mock()
    identity = Mock()
    identity.mappings.return_value.one_or_none.return_value = {"database_matches": True}
    objects = Mock()
    objects.tuples.return_value = [("rosterdesk", "workspaces", "r")]
    extras = Mock()
    extras.scalar_one.return_value = True
    connection.execute.side_effect = [Mock(), identity, objects, extras]
    with pytest.raises(DatabaseConfigurationError, match="empty application schema"):
        preflight(connection, "testing", "upgrade")


def test_development_preflight_requires_database_owner():
    connection = Mock()
    state = {
        "database_matches": True,
        "role_matches": True,
        "schema_owned": True,
        "database_owner_matches": False,
    }
    connection.execute.return_value.mappings.return_value.one_or_none.return_value = state
    with pytest.raises(DatabaseConfigurationError, match="ownership"):
        preflight(connection, "development", "upgrade")
    query = connection.execute.call_args_list[1]
    assert query.args[1] == {
        "db": "rosterdesk_dev",
        "runtime": "rosterdesk_app",
        "migrator": "rosterdesk_migrator",
    }
    assert "database_owner_matches" in str(query.args[0])
