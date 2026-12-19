import importlib.util
import socket
import traceback
from unittest.mock import MagicMock, Mock

import psycopg
import pytest
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core import database, database_verification
from app.core.config import Settings
from app.core.database import (
    DatabaseConfigurationError,
    DatabaseOperationError,
    create_migration_engine,
    create_runtime_engine,
    database_target,
    session_scope,
)
from app.core.database_verification import verification_passed, verify_local_role


@pytest.fixture(autouse=True)
def isolate_environment(monkeypatch):
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
        monkeypatch.delenv(name.lower(), raising=False)


def synthetic_url(role, db, host="localhost", query=""):
    marker = "fictional-credential"
    return f"postgresql+psycopg://{role}:{marker}@{host}/{db}{query}"


@pytest.fixture
def credentials():
    return {
        "database_url": synthetic_url("rosterdesk_app", "rosterdesk_dev"),
        "migration_database_url": synthetic_url("rosterdesk_migrator", "rosterdesk_dev"),
        "test_database_url": synthetic_url("rosterdesk_test_app", "rosterdesk_test"),
        "test_migration_database_url": synthetic_url("rosterdesk_test_migrator", "rosterdesk_test"),
    }


@pytest.mark.parametrize(
    ("environment", "purpose", "expected_db", "expected_role"),
    [
        ("development", "runtime", "rosterdesk_dev", "rosterdesk_app"),
        ("development", "migration", "rosterdesk_dev", "rosterdesk_migrator"),
        ("testing", "runtime", "rosterdesk_test", "rosterdesk_test_app"),
        ("testing", "migration", "rosterdesk_test", "rosterdesk_test_migrator"),
    ],
)
def test_select_database(credentials, environment, purpose, expected_db, expected_role):
    settings = Settings(app_env=environment, **credentials)
    url = database_target(settings, purpose)
    assert url.database == expected_db
    assert url.username == expected_role
    assert "fictional-credential" not in str(url)


@pytest.mark.parametrize("purpose", ["runtime", "migration"])
def test_engine_configuration(monkeypatch, credentials, purpose):
    factory = Mock()
    monkeypatch.setattr(database, "create_engine", factory)
    create = create_runtime_engine if purpose == "runtime" else create_migration_engine
    create(Settings(**credentials))
    options = factory.call_args.kwargs
    assert options["pool_size"] == (3 if purpose == "runtime" else 1)
    assert options["max_overflow"] == 0
    assert options["pool_timeout"] == 5
    assert options["pool_recycle"] == 300
    assert options["pool_pre_ping"] is True
    assert options["echo"] is False
    assert options["echo_pool"] is False
    assert options["hide_parameters"] is True
    assert options["connect_args"]["connect_timeout"] == 5
    assert options["connect_args"]["hostaddr"] == "127.0.0.1"
    assert "statement_timeout=" in options["connect_args"]["options"]
    assert "search_path=pg_catalog" in options["connect_args"]["options"]


@pytest.mark.parametrize("purpose", ["runtime", "migration"])
def test_no_missing_credential_fallback(credentials, purpose):
    name = "database_url" if purpose == "runtime" else "migration_database_url"
    settings = Settings(**{**credentials, name: None})
    with pytest.raises(DatabaseConfigurationError, match="Explicit database credentials"):
        database_target(settings, purpose)


@pytest.mark.parametrize(
    "url",
    [
        synthetic_url("postgres", "rosterdesk_dev"),
        synthetic_url("rosterdesk_owner", "rosterdesk_dev"),
        synthetic_url("rosterdesk_migrator", "rosterdesk_dev"),
        synthetic_url("rosterdesk_app", "rosterdesk_test"),
        synthetic_url("rosterdesk_app", "unrelated_database"),
        synthetic_url("rosterdesk_app", "rosterdesk_dev", "remote.example.invalid"),
        synthetic_url("rosterdesk_app", "rosterdesk_dev", "localhost:5433"),
        synthetic_url("rosterdesk_app", "rosterdesk_dev", query="?hostaddr=192.0.2.5"),
        "postgresql+psycopg://rosterdesk_app@localhost/rosterdesk_dev",
    ],
)
def test_local_unsafe_target_rejected(monkeypatch, url):
    constructor = Mock()
    monkeypatch.setattr(database, "create_engine", constructor)
    with pytest.raises(DatabaseConfigurationError):
        create_runtime_engine(Settings(database_url=url))
    constructor.assert_not_called()


def test_testing_missing_credentials_cannot_fall_back(credentials):
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="Explicit test database"):
        Settings(app_env="testing", **{**credentials, "test_migration_database_url": None})


@pytest.fixture
def production_credentials():
    return {
        "app_env": "production",
        "database_url": synthetic_url(
            "rosterdesk_app", "postgres", "database.example.invalid", "?sslmode=verify-full"
        ),
        "supabase_url": "https://identity.example.invalid",
        "supabase_publishable_key": "synthetic-public-value",
        "supabase_jwt_issuer": "https://identity.example.invalid/auth/v1",
        "supabase_jwks_url": "https://identity.example.invalid/auth/v1/jwks",
        "cors_allowed_origins": ("https://ui.example.invalid",),
    }


def test_production_tls(monkeypatch, production_credentials):
    factory = Mock()
    monkeypatch.setattr(database, "create_engine", factory)
    create_runtime_engine(Settings(**production_credentials))
    assert factory.call_args.kwargs["connect_args"]["sslmode"] == "verify-full"


@pytest.mark.parametrize(
    ("role", "query"),
    [
        ("postgres", "?sslmode=verify-full"),
        ("rosterdesk_app", "?sslmode=verify-full&user=postgres"),
        ("rosterdesk_app", "?sslmode=verify-full&host=remote.example.invalid"),
    ],
)
def test_production_forbids_admin_or_overrides(production_credentials, role, query):
    url = synthetic_url(role, "postgres", "database.example.invalid", query)
    with pytest.raises(DatabaseConfigurationError):
        create_runtime_engine(Settings(**{**production_credentials, "database_url": url}))


def test_import_and_engine_creation_are_lazy(monkeypatch, credentials):
    def blocked(*args, **kwargs):
        pytest.fail("Unexpected network or driver connection")

    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr("psycopg.connect", blocked)
    spec = importlib.util.spec_from_file_location(
        "app.core.database_import_probe", database.__file__
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    with monkeypatch.context() as import_guard:
        import_guard.setattr("sqlalchemy.create_engine", blocked)
        spec.loader.exec_module(module)
    engine = create_runtime_engine(Settings(**credentials))
    try:
        assert engine.pool.checkedout() == 0
    finally:
        engine.dispose()


@pytest.mark.parametrize("fail", [False, True])
def test_actual_session_transaction_and_cleanup(monkeypatch, credentials, fail):
    engine = create_runtime_engine(Settings(**credentials))
    real_session = Session(engine)
    commits = Mock()
    rollbacks = Mock()
    event.listen(real_session, "after_commit", commits)
    event.listen(real_session, "after_rollback", rollbacks)
    close = Mock(wraps=real_session.close)
    monkeypatch.setattr(real_session, "close", close)
    monkeypatch.setattr(database, "Session", lambda *args, **kwargs: real_session)
    try:
        if fail:
            with pytest.raises(RuntimeError, match="synthetic operation failure"):
                with session_scope(engine):
                    raise RuntimeError("synthetic operation failure")
            rollbacks.assert_called_once()
            commits.assert_not_called()
        else:
            with session_scope(engine) as session:
                assert session.in_transaction()
            commits.assert_called_once()
            rollbacks.assert_not_called()
        close.assert_called_once()
        assert not real_session.in_transaction()
        assert engine.pool.checkedout() == 0
    finally:
        engine.dispose()


def test_database_failure_is_sanitized(credentials):
    engine = create_runtime_engine(Settings(**credentials))
    try:
        with pytest.raises(DatabaseOperationError) as failure:
            with session_scope(engine):
                raise OperationalError("synthetic SQL", {}, Exception("fictional-credential"))
        assert "fictional-credential" not in "".join(traceback.format_exception(failure.value))
        assert engine.pool.checkedout() == 0
    finally:
        engine.dispose()


def test_verifier_refuses_production(production_credentials):
    with pytest.raises(DatabaseConfigurationError, match="limited to local"):
        verify_local_role(Settings(**production_credentials), "runtime")


def test_incomplete_verification_never_passes():
    assert not verification_passed({"connected": True, "server_version_num": 190000})


@pytest.mark.parametrize(
    ("connection_error", "expected_denial"),
    [
        ("permission denied for database", True),
        ("connection timed out fictional-credential", False),
        (None, False),
    ],
)
def test_cross_database_evidence_is_sanitized(
    monkeypatch, credentials, connection_error, expected_denial
):
    engine = MagicMock()
    connection = engine.connect.return_value.__enter__.return_value
    connection.execute.return_value.mappings.return_value.one.return_value = {
        "version_number": 190000,
        "database_matches": True,
        "role_matches": True,
        "schema_usage": True,
        "schema_create": False,
        "owns_schema": False,
        "owns_any_database": False,
        "owns_any_schema": False,
        "restricted_role": True,
        "no_role_memberships": True,
        "cross_grant": False,
    }
    monkeypatch.setattr(database_verification, "create_runtime_engine", Mock(return_value=engine))
    cross_connect = MagicMock()
    if connection_error:
        cross_connect.side_effect = psycopg.OperationalError(connection_error)
    monkeypatch.setattr(database_verification.psycopg, "connect", cross_connect)
    result = verify_local_role(Settings(**credentials), "runtime")
    assert result["cross_connection_denied"] is expected_denial
    assert verification_passed(result) is expected_denial
    assert cross_connect.call_args.kwargs["dbname"] == "rosterdesk_test"
    assert cross_connect.call_args.kwargs["user"] == "rosterdesk_app"
    assert "fictional-credential" not in str(result)
    engine.dispose.assert_called_once()
