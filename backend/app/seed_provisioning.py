"""Atomic local fictional workspace provisioning through the dedicated owner role."""

from sqlalchemy import Connection, select

from .core.config import Settings
from .core.database import DatabaseConfigurationError, create_migration_engine
from .core.migration_guard import preflight, validate_target
from .models import Base
from .seed_data import INSERT_ORDER, Fixture


class FixtureConflictError(RuntimeError):
    """Existing fixture content differs; no overwrite or destructive repair attempted."""


def table(table_name):
    return Base.metadata.tables[f"rosterdesk.{table_name}"]


def verify_existing(connection: Connection, fixture: Fixture) -> None:
    """Compare all scoped business rows, excluding server-generated timestamps."""
    for relation in Base.metadata.sorted_tables:
        fields = [col for col in relation.columns if col.name not in {"created_at", "updated_at"}]
        scope = relation.c.id if relation.name == "workspaces" else relation.c.workspace_id
        rows = connection.execute(select(*fields).where(scope == fixture.workspace_id)).mappings()
        actual = {row["id"]: dict(row) for row in rows}
        expected = {row["id"]: row for row in fixture.rows.get(relation.name, [])}
        if actual != expected:
            raise FixtureConflictError(f"Existing fictional fixture differs in {relation.name}")


def provision_in_transaction(connection: Connection, environment: str, fixture: Fixture) -> str:
    """Provision or verify a fixture inside an existing owner transaction.

    The outer transaction must roll back on error. The migration preflight also
    holds a transaction-level advisory lock, serializing concurrent provisioning.
    """
    if environment not in {"development", "testing"} or not connection.in_transaction():
        raise DatabaseConfigurationError("Explicit local provisioning transaction required")
    preflight(connection, environment, "check")
    workspace = table("workspaces")
    existing = connection.execute(
        select(workspace.c.id).where(workspace.c.id == fixture.workspace_id).with_for_update()
    ).scalar_one_or_none()
    if existing is not None:
        verify_existing(connection, fixture)
        return "unchanged"

    return insert_new_fixture(connection, fixture)


def insert_new_fixture(connection: Connection, fixture: Fixture) -> str:
    """Insert a new fixture after the caller verifies its dedicated owner and target."""
    if not connection.in_transaction():
        raise DatabaseConfigurationError("Fixture insertion requires a transaction")
    workspace = table("workspaces")
    name = fixture.rows["workspaces"][0]["name"]
    if (
        connection.execute(select(workspace.c.id).where(workspace.c.name == name)).first()
        is not None
    ):
        raise FixtureConflictError("Fictional workspace name already exists with another identity")

    for table_name in INSERT_ORDER:
        rows = fixture.rows[table_name]
        if not rows:
            continue
        relation = table(table_name)
        if table_name == "pods":
            # Composite lead FK is circular; establish employees before assigning leads.
            connection.execute(
                relation.insert(), [{**row, "lead_employee_id": None} for row in rows]
            )
        else:
            connection.execute(relation.insert(), rows)
        if table_name == "employees":
            pods = table("pods")
            for pod in fixture.rows["pods"]:
                connection.execute(
                    pods.update()
                    .where(pods.c.workspace_id == fixture.workspace_id, pods.c.id == pod["id"])
                    .values(lead_employee_id=pod["lead_employee_id"])
                )
    # Validate before commit; no partial repairs or upserts of existing data.
    verify_existing(connection, fixture)
    return "created"


def provision_fixture(settings: Settings, environment: str, database: str, fixture: Fixture) -> str:
    validate_target(environment, database)
    if settings.app_env != environment:
        raise DatabaseConfigurationError(
            "Provisioning settings must match the selected local target"
        )
    engine = create_migration_engine(settings)
    try:
        # Workspace and inactive membership creation require the owner. Keep the
        # complete bootstrap and audit event in one transaction rather than grant
        # runtime elevated privileges or split the fixture into partial commits.
        with engine.begin() as connection:
            return provision_in_transaction(connection, environment, fixture)
    finally:
        engine.dispose()
