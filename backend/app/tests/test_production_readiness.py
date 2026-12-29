"""Tests for production security headers, rate limiting, and configuration guards."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import Settings, validate_production_settings
from app.main import create_app


def test_validate_production_settings_catches_insecure_defaults():
    bad = Settings(
        app_env="production",
        debug=True,
        credentials_encryption_key="",
        cors_origins=["*"],
        clerk_secret_key="",
        clerk_jwks_url="",
    )
    issues = validate_production_settings(bad)
    assert len(issues) == 4

    good = Settings(
        app_env="production",
        debug=False,
        credentials_encryption_key="prod-fernet-secret-key-value",
        cors_origins=["https://app.gtmflow.io"],
        clerk_jwks_url="https://clerk.gtmflow.io/.well-known/jwks.json",
    )
    assert validate_production_settings(good) == []


def test_production_security_headers_and_rate_limiting():
    prod_settings = Settings(
        app_env="production",
        debug=False,
        rate_limit_per_minute=2,
        credentials_encryption_key="prod-fernet-secret-key-value",
        cors_origins=["https://app.gtmflow.io"],
        clerk_jwks_url="https://clerk.gtmflow.io/.well-known/jwks.json",
    )
    app = create_app(prod_settings)
    client = TestClient(app)

    # Health endpoint is exempt from rate limit and includes security headers
    h1 = client.get("/api/v1/health")
    assert h1.status_code == 200
    assert h1.headers["X-Content-Type-Options"] == "nosniff"
    assert h1.headers["X-Frame-Options"] == "DENY"
    assert "Strict-Transport-Security" in h1.headers

    # Non-health endpoints enforce rate_limit_per_minute=2
    r1 = client.get("/api/v1/accounts")
    r2 = client.get("/api/v1/accounts")
    r3 = client.get("/api/v1/accounts")
    assert r1.status_code == 401
    assert r2.status_code == 401
    assert r3.status_code == 429
    assert r3.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
    assert "Retry-After" in r3.headers
