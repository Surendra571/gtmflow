from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.database.models  # noqa: F401
from app.database.base import Base
from app.database.session import get_db
from app.main import create_app
from app.modules.auth.clerk import ClerkTokenVerifier
from app.modules.auth.dependencies import get_token_verifier

PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PUBLIC_KEY = PRIVATE_KEY.public_key()
ISSUER = "https://clerk.gtmflow.test"


class LocalJwkClient:
    def get_signing_key_from_jwt(self, _token: str) -> SimpleNamespace:
        return SimpleNamespace(key=PUBLIC_KEY)


def make_clerk_jwt(
    sub: str,
    email: str,
    full_name: str = "Test User",
    org_id: str | None = None,
    exp_delta_minutes: int = 30,
) -> str:
    now = datetime.now(UTC)
    payload: dict[str, object] = {
        "sub": sub,
        "email": email,
        "name": full_name,
        "iss": ISSUER,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=exp_delta_minutes)).timestamp()),
    }
    if org_id:
        payload["org_id"] = org_id
    return jwt.encode(payload, PRIVATE_KEY, algorithm="RS256")


@pytest.fixture()
def client_and_db() -> tuple[TestClient, sessionmaker[Session]]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    app = create_app()

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    def _override_verifier():
        return ClerkTokenVerifier(
            jwks_url="https://unused.local",
            issuer=ISSUER,
            jwk_client=LocalJwkClient(),
        )

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_token_verifier] = _override_verifier

    with TestClient(app) as test_client:
        yield test_client, session_factory

    engine.dispose()
