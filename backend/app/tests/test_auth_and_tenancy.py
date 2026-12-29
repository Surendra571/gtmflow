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
from app.database.models import Account, Organization, OrganizationMembership, UserProfile
from app.database.session import get_db
from app.main import create_app
from app.modules.auth.clerk import ClerkTokenVerifier
from app.modules.auth.dependencies import get_token_verifier
from app.modules.auth.permissions import Role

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


def test_clerk_jwt_verification_and_invalid_tokens(
    client_and_db: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = client_and_db

    # Missing credentials -> 401
    res = client.get("/api/v1/auth/me")
    assert res.status_code == 401

    # Expired token -> 401 TOKEN_EXPIRED
    expired = make_clerk_jwt("user_exp", "exp@acme.example", exp_delta_minutes=-5)
    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "TOKEN_EXPIRED"


def test_org_creation_invitations_and_role_permissions(
    client_and_db: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = client_and_db

    admin_token = make_clerk_jwt("clerk_admin", "admin@acme.example", "Alex Admin")

    # 1. Create organization -> creator becomes Admin
    create_res = client.post(
        "/api/v1/organizations",
        json={"name": "Acme RevOps", "clerk_org_id": "org_acme"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert create_res.status_code == 201
    org_id = create_res.json()["id"]

    # 2. Admin can inspect /auth/me and configure ICP
    me_res = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {admin_token}", "X-Organization-Id": org_id},
    )
    assert me_res.status_code == 200
    assert me_res.json()["role"] == Role.ADMIN.value

    icp_res = client.post(
        "/api/v1/accounts/icp-config",
        headers={"Authorization": f"Bearer {admin_token}", "X-Organization-Id": org_id},
    )
    assert icp_res.status_code == 200

    # 3. Admin invites GTM Ops Manager and Sales Rep
    ops_invite = client.post(
        "/api/v1/organizations/current/invitations",
        json={"email": "ops@acme.example", "full_name": "Jordan Ops", "role": "gtm_ops_manager"},
        headers={"Authorization": f"Bearer {admin_token}", "X-Organization-Id": org_id},
    )
    assert ops_invite.status_code == 201

    rep_invite = client.post(
        "/api/v1/organizations/current/invitations",
        json={"email": "rep@acme.example", "full_name": "Sam Rep", "role": "sales_rep"},
        headers={"Authorization": f"Bearer {admin_token}", "X-Organization-Id": org_id},
    )
    assert rep_invite.status_code == 201
    rep_user_id = rep_invite.json()["user_id"]

    # Link Clerk IDs to invited profiles (simulating Clerk login match)
    with session_factory() as db:
        ops_u = db.query(UserProfile).filter_by(email="ops@acme.example").one()
        ops_u.clerk_user_id = "clerk_ops"
        rep_u = db.query(UserProfile).filter_by(email="rep@acme.example").one()
        rep_u.clerk_user_id = "clerk_rep"
        db.commit()

    ops_token = make_clerk_jwt("clerk_ops", "ops@acme.example", "Jordan Ops")
    rep_token = make_clerk_jwt("clerk_rep", "rep@acme.example", "Sam Rep")

    # 4. GTM Ops Manager can import accounts, CANNOT configure ICP or manage org
    imp_res = client.post(
        "/api/v1/accounts/import",
        json={"name": "Assigned Co", "domain": "assigned.example", "assigned_user_id": rep_user_id},
        headers={"Authorization": f"Bearer {ops_token}", "X-Organization-Id": org_id},
    )
    assert imp_res.status_code == 201
    assigned_acc_id = imp_res.json()["id"]

    imp_unassigned = client.post(
        "/api/v1/accounts/import",
        json={"name": "Unassigned Co", "domain": "unassigned.example"},
        headers={"Authorization": f"Bearer {ops_token}", "X-Organization-Id": org_id},
    )
    assert imp_unassigned.status_code == 201
    unassigned_acc_id = imp_unassigned.json()["id"]

    assert (
        client.post(
            "/api/v1/accounts/icp-config",
            headers={"Authorization": f"Bearer {ops_token}", "X-Organization-Id": org_id},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            "/api/v1/organizations/current",
            json={"name": "Hacked"},
            headers={"Authorization": f"Bearer {ops_token}", "X-Organization-Id": org_id},
        ).status_code
        == 403
    )

    # 5. Sales Rep can ONLY see assigned accounts, CANNOT import or configure ICP
    rep_list = client.get(
        "/api/v1/accounts",
        headers={"Authorization": f"Bearer {rep_token}", "X-Organization-Id": org_id},
    )
    assert rep_list.status_code == 200
    assert [a["id"] for a in rep_list.json()["items"]] == [assigned_acc_id]

    assert (
        client.get(
            f"/api/v1/accounts/{unassigned_acc_id}",
            headers={"Authorization": f"Bearer {rep_token}", "X-Organization-Id": org_id},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/accounts/import",
            json={"name": "Blocked"},
            headers={"Authorization": f"Bearer {rep_token}", "X-Organization-Id": org_id},
        ).status_code
        == 403
    )


def test_cross_tenant_isolation_and_demo_read_only(
    client_and_db: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = client_and_db

    with session_factory() as db:
        org_a = Organization(name="Tenant A", slug="tenant-a", is_demo=False)
        org_b = Organization(name="Tenant B", slug="tenant-b", is_demo=False)
        demo_org = Organization(name="Demo Fictional", slug="demo-fictional", is_demo=True)
        user_a = UserProfile(clerk_user_id="clerk_a", email="a@tenanta.example")
        user_b = UserProfile(clerk_user_id="clerk_b", email="b@tenantb.example")
        db.add_all([org_a, org_b, demo_org, user_a, user_b])
        db.flush()

        db.add_all(
            [
                OrganizationMembership(
                    organization_id=org_a.id,
                    user_profile_id=user_a.id,
                    role=Role.ADMIN.value,
                ),
                OrganizationMembership(
                    organization_id=org_b.id,
                    user_profile_id=user_b.id,
                    role=Role.ADMIN.value,
                ),
            ]
        )
        acc_b = Account(
            organization_id=org_b.id,
            name="Secret Tenant B Account",
            normalized_name="secret tenant b account",
            domain="secretb.example",
        )
        acc_demo = Account(
            organization_id=demo_org.id,
            name="Fictional Demo Account",
            normalized_name="fictional demo account",
            domain="demo.example",
        )
        db.add_all([acc_b, acc_demo])
        db.commit()
        org_b_id = str(org_b.id)
        acc_b_id = str(acc_b.id)

    token_a = make_clerk_jwt("clerk_a", "a@tenanta.example")

    # Tenant A cannot spoof X-Organization-Id for Tenant B -> 403
    spoof_res = client.get(
        "/api/v1/accounts",
        headers={"Authorization": f"Bearer {token_a}", "X-Organization-Id": org_b_id},
    )
    assert spoof_res.status_code == 403
    assert spoof_res.json()["error"]["code"] == "FORBIDDEN_TENANT"

    # Tenant A cannot read Tenant B's account by ID -> 404
    cross_read = client.get(
        f"/api/v1/accounts/{acc_b_id}",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert cross_read.status_code == 404

    # Public Demo Mode: visitor can browse fictional demo data without signing in
    demo_list = client.get("/api/v1/accounts", headers={"X-Demo-Mode": "true"})
    assert demo_list.status_code == 200
    names = [a["name"] for a in demo_list.json()["items"]]
    assert names == ["Fictional Demo Account"]
    assert "Secret Tenant B Account" not in names

    # Public Demo Mode: all mutating endpoints are strictly read-only -> 403 DEMO_READ_ONLY
    demo_write = client.post(
        "/api/v1/accounts/import",
        json={"name": "Should Fail"},
        headers={"X-Demo-Mode": "true"},
    )
    assert demo_write.status_code == 403
    assert demo_write.json()["error"]["code"] == "DEMO_READ_ONLY"
