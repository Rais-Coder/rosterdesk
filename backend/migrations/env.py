"""Alembic environment; online credentials are supplied explicitly by the local runner."""

from alembic import context
from backend.app.core.config import Settings
from backend.app.core.database import DatabaseConfigurationError, create_migration_engine
from backend.app.core.migration_guard import (
    SCHEMA,
    include_name,
    include_object,
    offline_preflight_sql,
    preflight,
    validate_target,
)
from backend.app.models import Base

config = context.config
arguments = context.get_x_argument(as_dictionary=True)
offline = context.is_offline_mode()
environment = validate_target(arguments.get("environment"), arguments.get("database"))

options = {
    "target_metadata": Base.metadata,
    "version_table_schema": SCHEMA,
    "include_schemas": True,
    "include_name": include_name,
    "include_object": include_object,
    "compare_type": True,
    "compare_server_default": True,
    "transactional_ddl": True,
}

if offline:
    context.configure(dialect_name="postgresql", literal_binds=True, **options)
    with context.begin_transaction():
        context.execute(offline_preflight_sql(environment))
        context.run_migrations()
else:
    settings = config.attributes.get("migration_settings")
    purpose = config.attributes.get("migration_purpose")
    if not isinstance(settings, Settings) or settings.app_env != environment:
        raise DatabaseConfigurationError("Use the explicit local migration runner")
    engine = create_migration_engine(settings)
    try:
        with engine.begin() as connection:
            preflight(connection, environment, purpose)
            context.configure(connection=connection, **options)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
