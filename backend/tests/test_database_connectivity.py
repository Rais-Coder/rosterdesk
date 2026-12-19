"""Explicitly enabled, user-run local integration tests; no business table access."""

import os
from pathlib import Path

import pytest

from app.core.database_verification import (
    local_verification_settings,
    verification_passed,
    verify_local_role,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("ROSTERDESK_RUN_DB_INTEGRATION") != "1",
        reason="Local credentialed PostgreSQL verification requires explicit opt-in",
    ),
]


@pytest.mark.parametrize(
    ("environment", "purpose"),
    [
        ("development", "runtime"),
        ("development", "migration"),
        ("testing", "runtime"),
        ("testing", "migration"),
    ],
)
def test_local_postgresql_identity_and_privileges(environment, purpose):
    path = os.environ.get("ROSTERDESK_INTEGRATION_ENV_FILE")
    try:
        settings = local_verification_settings(environment, Path(path) if path else None)
        result = verify_local_role(settings, purpose)
    except Exception:
        pytest.fail(
            "Local configuration or verification failed; check credentials privately", pytrace=False
        )
    assert verification_passed(result), result
