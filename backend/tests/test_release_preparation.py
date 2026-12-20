"""Offline production artifacts and safe reviewer provisioning inputs."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from scripts.prepare_production_migration import ROOT, render_sql
from scripts.provision_production_reviewer import reviewer_fixture, validate_project

from app.core.config import Settings
from app.core.migration_guard import APP_TABLES, INITIAL_REVISION


def test_production_sql_preserves_frozen_tables_and_guards():
    import re

    sql = render_sql()
    assert (ROOT / "backend/migrations/production-initial-review.sql").read_text(
        encoding="utf-8"
    ) == sql
    created = set(re.findall(r"(?m)^CREATE TABLE rosterdesk\.(\w+)", sql))
    assert created == APP_TABLES | {"alembic_version"}
    assert sql.startswith("BEGIN;") and sql.rstrip().endswith("COMMIT;")
    assert "current_database() <> 'postgres'" in sql
    assert "session_user <> 'rosterdesk_migrator'" in sql
    assert INITIAL_REVISION in sql
    assert "rosterdesk_test_app" not in sql
    assert "Production migration postflight failed" in sql
    assert not re.search(r"(?m)^\s*(DROP|TRUNCATE)\b", sql)


def test_reviewer_fixture_isolated_expiring_and_repeatable():
    user = uuid4()
    now = datetime.now(UTC)
    fixture = reviewer_fixture("intended-feasible", user, 24, now)
    workspace = fixture.rows["workspaces"][0]
    assert workspace["is_demo"] and workspace["expires_at"] == now + timedelta(hours=24)
    assert len(fixture.rows["employees"]) == 32
    members = [m for m in fixture.rows["memberships"] if m["active"]]
    assert (
        len(members) == 1
        and members[0]["auth_user_id"] == user
        and members[0]["role"] == "ops_manager"
    )
    assert reviewer_fixture("intended-feasible", user, 24, now).workspace_id == fixture.workspace_id
    assert (
        reviewer_fixture("intended-feasible", uuid4(), 24, now).workspace_id != fixture.workspace_id
    )
    assert (
        reviewer_fixture("intentionally-incomplete", user, 24, now).workspace_id
        != fixture.workspace_id
    )


def test_production_project_guard():
    ref = "fictionalreviewproject"
    base = dict(
        app_env="production",
        supabase_url=f"https://{ref}.supabase.co",
        supabase_publishable_key="public-placeholder",
        supabase_jwt_issuer=f"https://{ref}.supabase.co/auth/v1",
        supabase_jwks_url=f"https://{ref}.supabase.co/auth/v1/.well-known/jwks.json",
        cors_allowed_origins=("https://frontend.example.invalid",),
        database_url=f"postgresql+psycopg://rosterdesk_app:fictional@db.{ref}.supabase.co:5432/postgres?sslmode=verify-full",
        migration_database_url=f"postgresql+psycopg://rosterdesk_migrator:fictional@db.{ref}.supabase.co:5432/postgres?sslmode=verify-full",
    )
    validate_project(Settings(**base), ref)
    with pytest.raises(ValueError):
        validate_project(Settings(**base), "otherproject")
    with pytest.raises(ValueError):
        validate_project(
            Settings(**{**base, "database_url": base["database_url"].replace(":5432", ":6543")}),
            ref,
        )


def test_production_runtime_guard_rejects_wrong_project_before_connection():
    from unittest.mock import Mock

    from app.core.database import DatabaseConfigurationError, verify_production_runtime

    settings = Settings(
        app_env="production",
        database_url="postgresql+psycopg://rosterdesk_app:fictional@db.otherproject.supabase.co/postgres?sslmode=verify-full",
        supabase_url="https://fictionalproject.supabase.co",
        supabase_publishable_key="public-placeholder",
        supabase_jwt_issuer="https://fictionalproject.supabase.co/auth/v1",
        supabase_jwks_url="https://fictionalproject.supabase.co/auth/v1/.well-known/jwks.json",
        cors_allowed_origins=("https://frontend.example.invalid",),
    )
    engine = Mock()
    with pytest.raises(DatabaseConfigurationError, match="does not match"):
        verify_production_runtime(engine, settings)
    engine.connect.assert_not_called()


def test_prepared_production_sql_body_matches_reviewed_transaction():
    from scripts.apply_production_migration import prepared_body

    body = prepared_body()
    assert not body.lstrip().startswith("BEGIN;")
    assert not body.rstrip().endswith("COMMIT;")
    assert "Production migration identity or private schema preflight failed" in body
    assert "Production migration postflight failed" in body


def test_qa_diagnostics_do_not_echo_credentials():
    from psycopg.errors import UniqueViolation
    from scripts.production_qa import QARejected, safe_diagnostic
    from sqlalchemy.exc import IntegrityError

    fake_secret = str(uuid4())
    error = IntegrityError(
        "SELECT " + fake_secret, {"password": fake_secret}, UniqueViolation(fake_secret)
    )
    detail = safe_diagnostic("fixture insert", error)
    assert "stage=fixture insert" in detail
    assert "category=IntegrityError" in detail
    assert "SQLSTATE=23505" in detail
    assert fake_secret not in detail
    assert fake_secret not in safe_diagnostic("login", ValueError(fake_secret))
    rejection = QARejected("Distinct QA accounts required")
    assert "reason=Distinct QA accounts required" in safe_diagnostic("subjects", rejection)


def test_qa_namespace_is_run_scoped_and_distinct_from_reviewers():
    from scripts.production_qa import qa_fixture

    subject, run_id = uuid4(), uuid4()
    now = datetime.now(UTC)
    reviewer = reviewer_fixture("intended-feasible", subject, 168, now)
    first = qa_fixture("intended-feasible", subject, run_id, now)
    assert first.workspace_id != reviewer.workspace_id
    assert first.workspace_id == qa_fixture("intended-feasible", subject, run_id, now).workspace_id
    assert first.workspace_id != qa_fixture("intended-feasible", subject, uuid4(), now).workspace_id
    assert first.rows["workspaces"][0]["expires_at"] == now + timedelta(hours=2)
    assert reviewer.rows["workspaces"][0]["expires_at"] == now + timedelta(hours=168)
    assert any(row["action"] == "qa_provision" for row in first.rows["audit_logs"])
    assert not any(row["action"] == "provision_reviewer" for row in first.rows["audit_logs"])


@pytest.mark.parametrize(
    ("logout_status", "refresh_status", "refresh_body", "expected"),
    [
        (204, 400, {"code": "refresh_token_not_found"}, True),
        (204, 400, {"code": 400, "error_code": "refresh_token_not_found"}, True),
        (204, 403, {"code": "session_not_found"}, True),
        (403, 400, {"code": "session_not_found"}, False),
        (204, 401, {"code": "bad_jwt"}, False),
        (500, 400, {"code": "session_not_found"}, False),
        (204, 500, {"code": "unexpected_failure"}, False),
        (204, 400, {"code": "refresh_token_already_used"}, False),
        (204, 400, {"code": 400, "error_code": "validation_failed"}, False),
        (204, 400, {"code": "refresh_token_not_found", "error_code": "bad_jwt"}, False),
        (204, 400, {"code": 400, "msg": "arbitrary response text"}, False),
        (204, 400, {"code": "user_not_found"}, False),
    ],
)
def test_qa_logout_requires_prior_validity_and_explicit_refresh_revocation(
    logout_status, refresh_status, refresh_body, expected
):
    from unittest.mock import Mock

    import httpx
    from scripts.production_qa import verify_logout

    client = Mock()
    client.post.side_effect = [
        httpx.Response(
            200, json={"access_token": "rotated-access", "refresh_token": "rotated-refresh"}
        ),
        httpx.Response(logout_status),
        httpx.Response(refresh_status, json=refresh_body),
    ]
    valid, detail = verify_logout(
        client, "fixture-key", {"Authorization": "Bearer synthetic"}, "original-refresh"
    )
    assert valid is expected
    assert "original-refresh" not in detail and "rotated-refresh" not in detail
    assert client.post.call_count == 3
    before, logout, after = client.post.call_args_list
    assert before.kwargs["json"] == {"refresh_token": "original-refresh"}
    assert logout.kwargs["headers"]["Authorization"] == "Bearer rotated-access"
    assert after.kwargs["json"] == {"refresh_token": "rotated-refresh"}
    assert after.kwargs["headers"]["X-Supabase-Api-Version"] == "2024-01-01"


def test_qa_logout_pre_refresh_invalid_does_not_claim_revocation():
    from unittest.mock import Mock

    import httpx
    from scripts.production_qa import verify_logout

    client = Mock()
    client.post.side_effect = [
        httpx.Response(400, json={"code": 400, "error_code": "refresh_token_not_found"}),
        httpx.Response(204),
    ]
    valid, detail = verify_logout(
        client, "fixture-key", {"Authorization": "Bearer synthetic"}, "original-refresh"
    )
    assert not valid and "prior validity unproven" in detail
    assert client.post.call_count == 2


def test_qa_logout_refresh_success_is_failure_and_rotated_session_retired():
    from unittest.mock import Mock

    import httpx
    from scripts.production_qa import verify_logout

    client = Mock()
    client.post.side_effect = [
        httpx.Response(
            200, json={"access_token": "rotated-access", "refresh_token": "rotated-refresh"}
        ),
        httpx.Response(204),
        httpx.Response(200, json={"access_token": "unexpected-synthetic"}),
        httpx.Response(204),
    ]
    valid, detail = verify_logout(
        client, "fixture-key", {"Authorization": "Bearer synthetic"}, "original-refresh"
    )
    assert not valid and "refresh unexpectedly succeeded" in detail
    assert client.post.call_count == 4
    assert client.post.call_args.kwargs["headers"]["Authorization"] == "Bearer unexpected-synthetic"


def test_sanitized_auth_error_never_logs_unknown_body_values():
    import httpx
    from scripts.production_qa import sanitized_auth_error

    marker = str(uuid4())
    assert (
        sanitized_auth_error(httpx.Response(400, json={"code": marker, "msg": marker}))
        == "unrecognized_error_code"
    )
    assert sanitized_auth_error(httpx.Response(400, content=marker)) == "non_json_response"
    assert sanitized_auth_error(httpx.Response(400, json=[marker])) == "non_object_response"


def test_qa_logout_unexpected_success_with_malformed_pair_fails():
    from unittest.mock import Mock

    import httpx
    from scripts.production_qa import verify_logout

    client = Mock()
    client.post.side_effect = [
        httpx.Response(
            200, json={"access_token": "rotated-access", "refresh_token": "rotated-refresh"}
        ),
        httpx.Response(204),
        httpx.Response(200, json={}),
    ]
    valid, detail = verify_logout(
        client, "fixture-key", {"Authorization": "Bearer synthetic"}, "original-refresh"
    )
    assert not valid and "cleanup unverified" in detail
    assert client.post.call_count == 3
