from datetime import UTC, datetime, timedelta
from time import monotonic
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.core.auth import AuthenticationError, TokenVerifier
from app.core.config import Settings
from app.main import create_app, csv_cell

PROJECT = "https://fictional.supabase.co"


@pytest.fixture
def identity():
    settings = Settings(
        supabase_url=PROJECT,
        supabase_jwt_issuer=PROJECT + "/auth/v1",
        supabase_jwks_url=PROJECT + "/auth/v1/.well-known/jwks.json",
    )
    verifier = TokenVerifier(settings)
    private = ec.generate_private_key(ec.SECP256R1())
    key = jwt.algorithms.ECAlgorithm.to_jwk(private.public_key(), as_dict=True)
    key.update(kid="fixture", alg="ES256", use="sig")
    verifier._keys = {"fixture": jwt.PyJWK.from_dict(key)}
    verifier._expiry = monotonic() + 300
    subject = uuid4()
    now = datetime.now(UTC)
    claims = dict(
        sub=str(subject),
        iss=settings.supabase_jwt_issuer,
        aud="authenticated",
        exp=now + timedelta(minutes=5),
        iat=now,
    )
    return verifier, private, subject, claims


def token(private, claims, algorithm="ES256", kid="fixture"):
    return "Bearer " + jwt.encode(claims, private, algorithm=algorithm, headers={"kid": kid})


def test_verified_identity(identity):
    verifier, private, subject, claims = identity
    assert verifier.verify(token(private, claims)) == subject


@pytest.mark.parametrize(
    "field,value",
    [
        ("aud", "incorrect"),
        ("iss", "https://untrusted.invalid"),
        ("sub", "invalid"),
        ("exp", datetime.now(UTC) - timedelta(minutes=1)),
    ],
)
def test_invalid_claims_fail_closed(identity, field, value):
    verifier, private, _, claims = identity
    with pytest.raises(AuthenticationError):
        verifier.verify(token(private, {**claims, field: value}))


def test_invalid_signature_and_algorithm(identity):
    verifier, _, _, claims = identity
    with pytest.raises(AuthenticationError):
        verifier.verify(token(ec.generate_private_key(ec.SECP256R1()), claims))
    with pytest.raises(AuthenticationError):
        verifier.verify(token("fictional-secret-for-negative-test-only-1234", claims, "HS256"))


def test_missing_claim_and_unknown_key(identity, monkeypatch):
    verifier, private, _, claims = identity
    monkeypatch.setattr(verifier, "_refresh", lambda: None)
    del claims["exp"]
    with pytest.raises(AuthenticationError):
        verifier.verify(token(private, claims))
    with pytest.raises(AuthenticationError):
        verifier.verify(token(private, claims, kid="unknown"))


def test_http_auth_body_limit_and_headers(identity):
    verifier, _, _, _ = identity
    app = create_app(engine=object(), verifier=verifier)
    with TestClient(app) as client:
        response = client.get("/health")
        assert (
            response.status_code == 200 and response.headers["x-content-type-options"] == "nosniff"
        )
        assert client.get("/api/v1/workspaces").status_code == 401
        response = client.post(
            "/api/v1/workspaces/" + str(uuid4()) + "/employees", content=b"x" * 262145
        )
        assert response.status_code == 413


@pytest.mark.parametrize("value", ["=1+1", " +cmd", "\t=1", "-1", "@SUM(1)"])
def test_csv_formula_neutralization(value):
    assert csv_cell(value).startswith("'")


def test_csv_safe_value():
    assert csv_cell("Fictional Employee") == "Fictional Employee"


def test_principal_resource_permissions():
    from app.api.resources import resource_query
    from app.core.authorization import Principal, RoleForbidden

    workspace, member, subject, own, other, pod, other_pod = (uuid4() for _ in range(7))
    lead = Principal(workspace, member, subject, "pod_lead", own, pod)
    employee = Principal(workspace, member, subject, "employee", own, pod)
    manager = Principal(workspace, member, subject, "ops_manager", None, None)
    assert lead.can_employee({"id": other, "pod_id": pod})
    assert not lead.can_employee({"id": other, "pod_id": other_pod})
    assert employee.can_employee({"id": own, "pod_id": pod})
    assert not employee.can_employee({"id": other, "pod_id": pod})
    assert not employee.can_brand({"pod_id": pod})
    assert manager.can_brand({"pod_id": other_pod})
    with pytest.raises(RoleForbidden):
        lead.require_manager()
    query = resource_query(employee, "employees").compile()
    assert workspace in query.params.values() and own in query.params.values()
    assert str(workspace) not in str(query)


def test_strict_resource_payloads():
    from pydantic import ValidationError

    from app.api.schemas import AllocationEdit, Employee

    body = {"name": "Fictional", "code": "E01", "pod_id": str(uuid4())}
    assert Employee.model_validate(body).capacity == 100
    for extra in (
        {"workspace_id": str(uuid4())},
        {"capacity": "90"},
        {"capacity": 101},
        {"max_weekly_days": 5.0},
    ):
        with pytest.raises(ValidationError):
            Employee.model_validate({**body, **extra})
    with pytest.raises(ValidationError):
        AllocationEdit.model_validate(
            {"brand_process_id": str(uuid4()), "shift_id": str(uuid4()), "capacity_points": 0}
        )


def test_exact_cors_and_security_headers(identity):
    verifier, _, _, _ = identity
    app = create_app(engine=object(), verifier=verifier)
    with TestClient(app) as client:
        origin = {
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        }
        allowed = client.options("/api/v1/workspaces", headers=origin)
        assert allowed.status_code == 200
        assert allowed.headers["access-control-allow-origin"] == origin["Origin"]
        assert "access-control-allow-credentials" not in allowed.headers
        denied = client.options(
            "/api/v1/workspaces", headers={**origin, "Origin": "https://evil.invalid"}
        )
        assert denied.status_code == 400
        assert "access-control-allow-origin" not in denied.headers
        oversized = client.post("/api/v1/workspaces", content=b"x" * 262145)
        assert oversized.status_code == 413
        assert oversized.headers["x-content-type-options"] == "nosniff"
        assert oversized.headers["cache-control"] == "no-store"


def test_production_hsts_and_no_debug(identity):
    verifier, _, _, _ = identity
    config = Settings(
        app_env="production",
        database_url="postgresql+psycopg://rosterdesk_app@db.example.invalid/postgres?sslmode=verify-full",
        supabase_url=PROJECT,
        supabase_publishable_key="public-placeholder",
        supabase_jwt_issuer=PROJECT + "/auth/v1",
        supabase_jwks_url=PROJECT + "/auth/v1/.well-known/jwks.json",
        cors_allowed_origins=("https://frontend.example.invalid",),
    )
    app = create_app(config, engine=object(), verifier=verifier)
    assert app.debug is False
    with TestClient(app) as client:
        response = client.get("/health")
        assert response.headers["strict-transport-security"] == "max-age=31536000"
        assert (
            response.headers["content-security-policy"]
            == "default-src 'none'; frame-ancestors 'none'"
        )
        assert client.get("/docs").status_code == 404


def test_rate_limit_resets_at_next_minute(monkeypatch):
    from fastapi import HTTPException

    from app.main import RateLimiter

    monkeypatch.setattr("app.main.monotonic", lambda: 60)
    limiter = RateLimiter()
    for _ in range(30):
        limiter.check(("anonymous", "fictional"), 30)
    with pytest.raises(HTTPException) as error:
        limiter.check(("anonymous", "fictional"), 30)
    assert error.value.status_code == 429
    monkeypatch.setattr("app.main.monotonic", lambda: 120)
    limiter.check(("anonymous", "fictional"), 30)


@pytest.mark.parametrize("leading", ["\x00", "\u200b", "\u00a0", "\ufeff"])
def test_csv_leading_control_and_unicode_space(leading):
    assert csv_cell(leading + "=2+2").startswith("'")
