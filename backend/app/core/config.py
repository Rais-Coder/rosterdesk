"""Validated, environment-only application configuration with no import-time I/O."""

from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, StringConstraints, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

NonemptyString = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Settings(BaseSettings):
    """Load settings explicitly from process environment or constructor arguments."""

    model_config = SettingsConfigDict(
        env_file=None,
        extra="forbid",
        hide_input_in_errors=True,
        env_ignore_empty=True,
        frozen=True,
    )

    app_name: NonemptyString = "RosterDesk"
    app_env: Literal["development", "testing", "production"] = "development"
    app_debug: bool = False

    database_url: SecretStr | None = None
    migration_database_url: SecretStr | None = None
    test_database_url: SecretStr | None = None
    test_migration_database_url: SecretStr | None = None

    supabase_url: NonemptyString | None = None
    supabase_publishable_key: SecretStr | None = None
    supabase_jwt_issuer: NonemptyString | None = None
    supabase_jwt_audience: NonemptyString = "authenticated"
    supabase_jwks_url: NonemptyString | None = None
    cors_allowed_origins: tuple[str, ...] = ("http://localhost:5173",)

    solver_max_time_seconds: Annotated[int, Field(ge=1, le=10)] = 10
    solver_num_workers: Annotated[int, Field(ge=1, le=1)] = 1
    max_concurrent_solves: Annotated[int, Field(ge=1, le=1)] = 1
    backend_workers: Annotated[int, Field(ge=1, le=1)] = 1

    demo_enabled: bool = False
    demo_workspace_ttl_hours: Annotated[int, Field(ge=1, le=8760)] = 24
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    @field_validator(
        "database_url",
        "migration_database_url",
        "test_database_url",
        "test_migration_database_url",
    )
    @classmethod
    def validate_database_url(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        try:
            url = make_url(value.get_secret_value())
        except (ArgumentError, ValueError):
            raise ValueError("Invalid PostgreSQL connection URL") from None
        if (
            url.drivername not in {"postgresql", "postgresql+psycopg"}
            or not url.host
            or not url.database
            or not url.username
        ):
            raise ValueError("A PostgreSQL URL with explicit host, database and user is required")
        # Normalize the generic PostgreSQL scheme to the installed Psycopg 3 driver.
        return SecretStr(
            url.set(drivername="postgresql+psycopg").render_as_string(hide_password=False)
        )

    @field_validator("supabase_url", "supabase_jwt_issuer", "supabase_jwks_url")
    @classmethod
    def validate_identity_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parsed = urlsplit(value)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Identity endpoints must be HTTPS URLs without credentials")
        if parsed.query or parsed.fragment:
            raise ValueError("Identity endpoints must not contain queries or fragments")
        return value

    @field_validator("cors_allowed_origins")
    @classmethod
    def validate_origins(cls, origins: tuple[str, ...]) -> tuple[str, ...]:
        if not origins:
            raise ValueError("At least one CORS origin is required")
        for origin in origins:
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or "*" in origin
                or parsed.username
                or parsed.password
                or parsed.path
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError("CORS origins must be explicit HTTP(S) origins")
            # Accessing port verifies its numeric range.
            _ = parsed.port
        return origins

    @model_validator(mode="after")
    def enforce_environment(self) -> "Settings":
        if self.app_env == "testing":
            self.validate_test_database(self.test_database_url, "rosterdesk_test_app")
            self.validate_test_database(
                self.test_migration_database_url, "rosterdesk_test_migrator"
            )
        if self.app_env == "production":
            if self.app_debug:
                raise ValueError("Production debug mode is prohibited")
            if any(urlsplit(origin).scheme != "https" for origin in self.cors_allowed_origins):
                raise ValueError("Production CORS origins must use HTTPS")
            required = (
                self.database_url,
                self.supabase_url,
                self.supabase_publishable_key,
                self.supabase_jwt_issuer,
                self.supabase_jwks_url,
            )
            if any(value is None for value in required):
                raise ValueError("Required production configuration is missing")
            if not self.supabase_publishable_key.get_secret_value().strip():
                raise ValueError("Supabase publishable key is required")
            for secret in (self.database_url, self.migration_database_url):
                if secret is not None:
                    url = make_url(secret.get_secret_value())
                    if url.query.get("sslmode") != "verify-full":
                        raise ValueError("Production PostgreSQL requires sslmode=verify-full")
        return self

    @staticmethod
    def validate_test_database(secret: SecretStr | None, role: str) -> None:
        if secret is None:
            raise ValueError("Explicit test database credentials are required")
        url = make_url(secret.get_secret_value())
        if (
            url.host not in {"localhost", "127.0.0.1", "::1"}
            or url.database != "rosterdesk_test"
            or url.username != role
            or url.query
        ):
            raise ValueError("Test database must use the dedicated local database and test role")

    @property
    def runtime_database_url(self) -> SecretStr | None:
        return self.test_database_url if self.app_env == "testing" else self.database_url

    @property
    def effective_migration_database_url(self) -> SecretStr | None:
        return (
            self.test_migration_database_url
            if self.app_env == "testing"
            else self.migration_database_url
        )
