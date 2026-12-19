import importlib
import socket
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings


@pytest.fixture(autouse=True)
def isolated_settings_environment(monkeypatch):
    """Remove only known settings variables; never load a real dotenv file."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
        monkeypatch.delenv(name.lower(), raising=False)


@pytest.fixture
def test_credentials():
    return {
        "TEST_DATABASE_URL": "postgresql+psycopg://rosterdesk_test_app@localhost/rosterdesk_test",
        "TEST_MIGRATION_DATABASE_URL": (
            "postgresql+psycopg://rosterdesk_test_migrator@localhost/rosterdesk_test"
        ),
    }


@pytest.fixture
def production_settings():
    return {
        "APP_ENV": "production",
        "DATABASE_URL": "postgresql+psycopg://runtime@db.example.invalid/roster?sslmode=verify-full",
        "SUPABASE_URL": "https://identity.example.invalid",
        "SUPABASE_PUBLISHABLE_KEY": "synthetic-public-value",
        "SUPABASE_JWT_ISSUER": "https://identity.example.invalid/auth/v1",
        "SUPABASE_JWKS_URL": "https://identity.example.invalid/auth/v1/.well-known/jwks.json",
        "CORS_ALLOWED_ORIGINS": '["https://ui.example.invalid"]',
    }


def set_environment(monkeypatch, values):
    for key, value in values.items():
        monkeypatch.setenv(key, value)


def test_development_configuration(monkeypatch):
    set_environment(
        monkeypatch,
        {
            "APP_NAME": "Fictional Roster",
            "APP_ENV": "development",
            "APP_DEBUG": "true",
            "CORS_ALLOWED_ORIGINS": '["http://localhost:5173"]',
            "SOLVER_NUM_WORKERS": "1",
            "MAX_CONCURRENT_SOLVES": "1",
            "BACKEND_WORKERS": "1",
            "DEMO_WORKSPACE_TTL_HOURS": "168",
        },
    )
    settings = Settings()
    assert settings.app_name == "Fictional Roster"
    assert settings.app_debug is True
    assert settings.runtime_database_url is None
    assert settings.log_level == "INFO"
    assert settings.demo_workspace_ttl_hours == 168


def test_testing_uses_explicit_distinct_credentials(monkeypatch, test_credentials):
    set_environment(
        monkeypatch,
        {
            **test_credentials,
            "APP_ENV": "testing",
            "DATABASE_URL": "postgresql+psycopg://rosterdesk_app@localhost/rosterdesk_dev",
            "MIGRATION_DATABASE_URL": "postgresql+psycopg://rosterdesk_migrator@localhost/rosterdesk_dev",
        },
    )
    settings = Settings()
    assert settings.runtime_database_url.get_secret_value() == test_credentials["TEST_DATABASE_URL"]
    assert (
        settings.effective_migration_database_url.get_secret_value()
        == (test_credentials["TEST_MIGRATION_DATABASE_URL"])
    )


@pytest.mark.parametrize("missing", ["TEST_DATABASE_URL", "TEST_MIGRATION_DATABASE_URL"])
def test_testing_never_falls_back(monkeypatch, test_credentials, missing):
    values = {key: value for key, value in test_credentials.items() if key != missing}
    set_environment(
        monkeypatch,
        {
            **values,
            "APP_ENV": "testing",
            "DATABASE_URL": "postgresql://app@localhost/rosterdesk_dev",
            "MIGRATION_DATABASE_URL": "postgresql://owner@localhost/rosterdesk_dev",
        },
    )
    with pytest.raises(ValidationError, match="Explicit test database"):
        Settings()


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://rosterdesk_test_app@localhost/rosterdesk_dev",
        "postgresql://rosterdesk_test_app@remote.example.invalid/rosterdesk_test",
        "postgresql://rosterdesk_app@localhost/rosterdesk_test",
        "postgresql://rosterdesk_test_app@localhost/rosterdesk_test?host=remote.example.invalid",
    ],
)
def test_test_database_target_guard(monkeypatch, test_credentials, url):
    set_environment(
        monkeypatch, {**test_credentials, "APP_ENV": "testing", "TEST_DATABASE_URL": url}
    )
    with pytest.raises(ValidationError, match="dedicated local database"):
        Settings()


def test_valid_production(monkeypatch, production_settings):
    set_environment(monkeypatch, production_settings)
    assert Settings().app_env == "production"


@pytest.mark.parametrize(
    "missing",
    [
        "DATABASE_URL",
        "SUPABASE_URL",
        "SUPABASE_PUBLISHABLE_KEY",
        "SUPABASE_JWT_ISSUER",
        "SUPABASE_JWKS_URL",
    ],
)
def test_missing_production_setting(monkeypatch, production_settings, missing):
    set_environment(
        monkeypatch, {key: value for key, value in production_settings.items() if key != missing}
    )
    with pytest.raises(ValidationError, match="Required production configuration"):
        Settings()


@pytest.mark.parametrize(
    ("name", "value", "message"),
    [
        ("APP_DEBUG", "true", "Production debug"),
        ("CORS_ALLOWED_ORIGINS", '["*"]', "explicit HTTP"),
        ("CORS_ALLOWED_ORIGINS", '["https://*.example.invalid"]', "explicit HTTP"),
        ("CORS_ALLOWED_ORIGINS", '["http://ui.example.invalid"]', "must use HTTPS"),
        ("DATABASE_URL", "postgresql://runtime@db.example.invalid/roster", "sslmode=verify-full"),
    ],
)
def test_insecure_production_rejected(monkeypatch, production_settings, name, value, message):
    set_environment(monkeypatch, {**production_settings, name: value})
    with pytest.raises(ValidationError, match=message):
        Settings()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("APP_ENV", "staging"),
        ("SOLVER_MAX_TIME_SECONDS", "0"),
        ("SOLVER_MAX_TIME_SECONDS", "11"),
        ("SOLVER_NUM_WORKERS", "0"),
        ("SOLVER_NUM_WORKERS", "2"),
        ("BACKEND_WORKERS", "2"),
        ("MAX_CONCURRENT_SOLVES", "2"),
        ("DEMO_WORKSPACE_TTL_HOURS", "0"),
        ("LOG_LEVEL", "INVALID"),
    ],
)
def test_invalid_configuration(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        Settings()


def test_secrets_are_masked(monkeypatch):
    marker = "fictional-test-marker"
    url = f"postgresql://fixture:{marker}@localhost/rosterdesk_dev"
    set_environment(monkeypatch, {"DATABASE_URL": url, "SUPABASE_PUBLISHABLE_KEY": marker})
    settings = Settings()
    assert marker not in repr(settings)
    assert marker not in str(settings.model_dump())
    assert marker not in settings.model_dump_json()
    monkeypatch.setenv("DATABASE_URL", f"invalid-{marker}")
    with pytest.raises(ValidationError) as exc:
        Settings()
    assert marker not in str(exc.value)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("DATABASE_URL", "sqlite:///fixture.db"),
        ("SUPABASE_URL", "http://identity.example.invalid"),
        ("SUPABASE_JWT_ISSUER", "https://identity.example.invalid?query=1"),
        ("CORS_ALLOWED_ORIGINS", "[]"),
    ],
)
def test_invalid_security_endpoints(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        Settings()


def test_blank_production_key(monkeypatch, production_settings):
    set_environment(monkeypatch, {**production_settings, "SUPABASE_PUBLISHABLE_KEY": " "})
    with pytest.raises(ValidationError, match="publishable key is required"):
        Settings()


def test_generic_postgresql_url_selects_psycopg():
    settings = Settings(database_url="postgresql://fixture@localhost/rosterdesk_dev")
    assert settings.runtime_database_url.get_secret_value() == (
        "postgresql+psycopg://fixture@localhost/rosterdesk_dev"
    )


def test_import_does_not_read_dotenv_or_connect(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("Configuration import attempted a network connection")

    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    original_open = Path.open

    def guarded_open(path, *args, **kwargs):
        if path.name == ".env" or path.name.startswith(".env."):
            pytest.fail("Configuration attempted to read a dotenv file")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded_open)
    assert Settings.model_config["env_file"] is None
    # Guard both module initialization and explicit settings construction.
    module = importlib.import_module("app.core.config")
    importlib.reload(module)
    assert module.Settings().app_env == "development"
