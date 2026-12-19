"""Verify Supabase access tokens against a bounded, trusted JWKS cache."""

import json
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit
from uuid import UUID

import httpx
import jwt

from .config import Settings


class AuthenticationError(ValueError):
    """Invalid or unverifiable credentials."""


class TokenVerifier:
    ALGORITHMS = ("ES256", "RS256")
    MAX_TOKEN = 8192
    MAX_JWKS = 65536

    def __init__(self, settings: Settings):
        self.issuer = settings.supabase_jwt_issuer
        self.audience = settings.supabase_jwt_audience
        self.url = settings.supabase_jwks_url
        if not self.issuer or not self.url or not settings.supabase_url:
            raise AuthenticationError("Identity configuration required")
        project = settings.supabase_url.rstrip("/")
        if (
            self.issuer != project + "/auth/v1"
            or self.url != self.issuer + "/.well-known/jwks.json"
        ):
            raise AuthenticationError("Identity issuer and keys must match configured project")
        if urlsplit(self.url).scheme != "https":
            raise AuthenticationError("HTTPS identity keys required")
        self._keys = {}
        self._expiry = 0.0
        self._last_attempt = float("-inf")
        self._lock = Lock()

    def _refresh(self) -> None:
        now = monotonic()
        if now - self._last_attempt < 10:
            return
        self._last_attempt = now
        try:
            content = bytearray()
            with httpx.Client(timeout=5, follow_redirects=False, trust_env=False) as client:
                with client.stream(
                    "GET", self.url, headers={"Accept": "application/json"}
                ) as response:
                    response.raise_for_status()
                    for chunk in response.iter_bytes():
                        content.extend(chunk)
                        if len(content) > self.MAX_JWKS:
                            raise AuthenticationError("Identity keys exceed limit")
            document = json.loads(content)
            keys = document["keys"]
            if not isinstance(keys, list) or len(keys) > 32:
                raise AuthenticationError("Invalid identity key set")
            verified = {}
            for key in keys:
                if not isinstance(key, dict):
                    raise AuthenticationError("Invalid identity key")
                kid, algorithm = key.get("kid"), key.get("alg")
                if (
                    algorithm not in self.ALGORITHMS
                    or key.get("use", "sig") != "sig"
                    or "verify" not in key.get("key_ops", ["verify"])
                ):
                    continue
                if not isinstance(kid, str) or not 0 < len(kid) <= 256 or kid in verified:
                    raise AuthenticationError("Invalid identity key identifier")
                if algorithm == "ES256" and (key.get("kty"), key.get("crv")) != ("EC", "P-256"):
                    continue
                if algorithm == "RS256" and key.get("kty") != "RSA":
                    continue
                verified[kid] = jwt.PyJWK.from_dict(key, algorithm=algorithm)
            if not verified:
                raise AuthenticationError("No supported identity keys")
            self._keys = verified
            self._expiry = monotonic() + 300
        except (httpx.HTTPError, jwt.PyJWTError, ValueError, KeyError, TypeError, AttributeError):
            raise AuthenticationError("Identity verification unavailable") from None

    def verify(self, authorization: str | None) -> UUID:
        if not authorization or len(authorization) > self.MAX_TOKEN + 7:
            raise AuthenticationError("Bearer token required")
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token or " " in token:
            raise AuthenticationError("Bearer token required")
        try:
            header = jwt.get_unverified_header(token)
            algorithm, kid = header.get("alg"), header.get("kid")
            if (
                algorithm not in self.ALGORITHMS
                or not isinstance(kid, str)
                or not 0 < len(kid) <= 256
            ):
                raise AuthenticationError("Unsupported token header")
            with self._lock:
                if monotonic() >= self._expiry or kid not in self._keys:
                    self._refresh()
                key = self._keys.get(kid)
                if monotonic() >= self._expiry or key is None or key.algorithm_name != algorithm:
                    raise AuthenticationError("Identity key unavailable")
            claims = jwt.decode(
                token,
                key.key,
                algorithms=[algorithm],
                issuer=self.issuer,
                audience=self.audience,
                options={"require": ["sub", "iss", "aud", "exp", "iat"]},
            )
            return UUID(claims["sub"])
        except (jwt.PyJWTError, ValueError, TypeError, KeyError, AttributeError):
            raise AuthenticationError("Invalid or expired access token") from None
