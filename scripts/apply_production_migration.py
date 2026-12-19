"""Apply the previously reviewed initial production SQL only to a confirmed project."""

import argparse
from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text

from backend.app.core.config import Settings
from backend.app.core.database import create_migration_engine
from backend.app.core.migration_guard import SCHEMA, include_name, include_object
from backend.app.models import Base
from scripts.prepare_production_migration import ROOT, render_sql
from scripts.provision_production_reviewer import preflight_production, validate_project


def prepared_body():
    approved = (ROOT / "backend/migrations/production-initial-review.sql").read_text(
        encoding="utf-8"
    )
    if approved != render_sql():
        raise ValueError("Production review artifact differs from frozen migration")
    if not approved.startswith("BEGIN;") or not approved.rstrip().endswith("COMMIT;"):
        raise ValueError("Unexpected migration transaction structure")
    return approved.removeprefix("BEGIN;").rstrip().removesuffix("COMMIT;")


def check_drift(connection):
    context = MigrationContext.configure(
        connection,
        opts={
            "target_metadata": Base.metadata,
            "version_table_schema": SCHEMA,
            "include_schemas": True,
            "include_name": include_name,
            "include_object": include_object,
            "compare_type": True,
            "compare_server_default": True,
        },
    )
    if compare_metadata(context, Base.metadata):
        raise ValueError("Production schema drift detected")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("upgrade", "check"))
    parser.add_argument("--project-ref", required=True)
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--confirm-production", action="store_true", required=True)
    args = parser.parse_args()
    engine = None
    try:
        settings = Settings(_env_file=args.env_file)
        validate_project(settings, args.project_ref)
        body = prepared_body()
        engine = create_migration_engine(settings)
        with engine.begin() as connection:
            identity = connection.execute(
                text(
                    "SELECT current_database()='postgres' AND current_user='rosterdesk_migrator' "
                    "AND session_user='rosterdesk_migrator'"
                )
            ).scalar_one()
            if not identity:
                raise ValueError("Production migration identity mismatch")
            if args.operation == "upgrade":
                # The reviewed SQL executes inside this outer transaction, including both guards.
                with connection.connection.driver_connection.cursor() as cursor:
                    cursor.execute(body, prepare=False)
                    while cursor.nextset():
                        pass
            preflight_production(connection)
            check_drift(connection)
        print(
            f"Production {args.operation} verified for the explicitly selected project."
        )
        return 0
    except Exception:
        print(
            "Production operation blocked or failed. No successful migration reported; inspect privately."
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
