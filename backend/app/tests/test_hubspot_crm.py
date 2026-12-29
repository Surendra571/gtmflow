"""Mocked and live-capable integration tests for the HubSpot CRM module."""

from __future__ import annotations

import json
import os
import uuid

import httpx
import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import (
    decrypt_credentials,
    encrypt_credentials,
    sign_oauth_state,
    verify_oauth_state,
)
from app.database.models import (
    Account,
    ApprovalRequest,
    CrmConnection,
    CrmSyncLog,
    Organization,
)
from app.integrations.hubspot.client import (
    HubSpotClient,
    HubSpotPermanentError,
    HubSpotTransientError,
)
from app.modules.approvals.service import build_canonical_snapshot, compute_snapshot_hash
from app.modules.crm.service import sync_approved_account_sync
from app.tests.conftest import make_clerk_jwt


def _create_org_and_headers(client, *, label: str) -> tuple[dict[str, str], uuid.UUID]:
    tok = make_clerk_jwt(
        sub=f"user_{label}_{uuid.uuid4().hex[:6]}",
        email=f"{label}@hubspottest.dev",
        full_name="HubSpot Tester",
    )
    org_resp = client.post(
        "/api/v1/organizations",
        json={"name": f"HubSpot Test Org {label}"},
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert org_resp.status_code == 201, org_resp.text
    org_id = org_resp.json()["id"]
    return {"Authorization": f"Bearer {tok}", "X-Organization-Id": org_id}, uuid.UUID(org_id)


def _seed_org_and_account(
    client, session_factory, *, approved: bool
) -> tuple[dict[str, str], uuid.UUID, uuid.UUID]:
    headers, org_id = _create_org_and_headers(client, label=uuid.uuid4().hex[:6])

    acc_resp = client.post(
        "/api/v1/accounts",
        json={
            "name": "Acme Robotics",
            "domain": "acmerobotics.io",
            "website": "https://acmerobotics.io",
            "industry": "Robotics",
            "employee_range": "51-200",
            "country": "United States",
        },
        headers=headers,
    )
    assert acc_resp.status_code == 201, acc_resp.text
    account_id = uuid.UUID(acc_resp.json()["id"])

    contact_resp = client.post(
        "/api/v1/contacts",
        json={
            "first_name": "Ada",
            "last_name": "Lovelace",
            "email": "ada@acmerobotics.io",
            "job_title": "VP Operations",
            "account_id": str(account_id),
        },
        headers=headers,
    )
    assert contact_resp.status_code == 201, contact_resp.text

    if approved:
        with session_factory() as db:
            account = db.scalar(select(Account).where(Account.id == account_id))
            assert account is not None
            proposed = {
                "account_name": account.name,
                "domain": account.domain,
            }
            snapshot = build_canonical_snapshot(account, proposed)
            approval = ApprovalRequest(
                organization_id=account.organization_id,
                account_id=account.id,
                approval_type="crm_sync",
                status="approved",
                summary="Approve Acme Robotics for HubSpot sync",
                proposed_changes_json=proposed,
                approved_snapshot_hash=compute_snapshot_hash(snapshot),
            )
            db.add(approval)
            account.approval_status = "approved"
            db.commit()

    return headers, org_id, account_id


def test_credential_encryption_and_oauth_state_validation():
    settings = get_settings()
    secret_payload = {"access_token": "pat-secret-123", "refresh_token": "ref-456"}
    encrypted = encrypt_credentials(secret_payload, settings)
    assert "pat-secret-123" not in encrypted
    assert decrypt_credentials(encrypted, settings) == secret_payload

    state_payload = {"org_id": "org_123", "nonce": "abc"}
    state = sign_oauth_state(state_payload, settings)
    verified = verify_oauth_state(state, settings)
    assert verified["org_id"] == "org_123"
    assert verified["nonce"] == "abc"
    assert "exp" in verified

    tampered = state[:-4] + "zzzz"
    with pytest.raises(AppError):
        verify_oauth_state(tampered, settings)


def test_demo_mode_cannot_trigger_crm_sync(client_and_db):
    client, session_factory = client_and_db
    with session_factory() as db:
        db.add(
            Organization(
                name="Public Demo Workspace",
                slug=f"demo-{uuid.uuid4().hex[:6]}",
                is_demo=True,
            )
        )
        db.commit()

    resp = client.post(
        "/api/v1/crm-sync/sync",
        json={"account_ids": [str(uuid.uuid4())]},
        headers={"X-Demo-Mode": "true"},
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "DEMO_READ_ONLY"


def test_sync_requires_human_approval(client_and_db):
    client, session_factory = client_and_db
    headers, org_id, account_id = _seed_org_and_account(client, session_factory, approved=False)

    with session_factory() as db:
        conn = CrmConnection(
            organization_id=org_id,
            provider="hubspot",
            is_active=True,
            encrypted_credentials=encrypt_credentials({"access_token": "pat-test"}, get_settings()),
            metadata_json={"auth_mode": "private_app_token"},
        )
        db.add(conn)
        db.commit()

    resp = client.post(
        "/api/v1/crm-sync/sync",
        json={"account_ids": [str(account_id)]},
        headers=headers,
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "APPROVAL_REQUIRED"


def test_hubspot_token_connect_properties_and_mappings(client_and_db, monkeypatch):
    client, _ = client_and_db
    headers, _ = _create_org_and_headers(client, label="conn")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/crm/v3/properties/companies" and request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "name": "name",
                            "label": "Company name",
                            "type": "string",
                            "fieldType": "text",
                        },
                        {
                            "name": "domain",
                            "label": "Company Domain Name",
                            "type": "string",
                            "fieldType": "text",
                        },
                    ]
                },
            )
        return httpx.Response(404, json={"message": "Not found"})

    mock_http = httpx.Client(
        base_url="https://api.hubapi.com", transport=httpx.MockTransport(handler)
    )
    monkeypatch.setattr(
        "app.modules.crm.router.HubSpotClient",
        lambda **kwargs: HubSpotClient(**{**kwargs, "http_client": mock_http}),
    )
    monkeypatch.setattr(
        "app.modules.crm.service.HubSpotClient",
        lambda **kwargs: HubSpotClient(**{**kwargs, "http_client": mock_http}),
    )

    connect_resp = client.put(
        "/api/v1/integrations/hubspot/token",
        json={"access_token": "pat-na1-test-token-value", "portal_id": "123456"},
        headers=headers,
    )
    assert connect_resp.status_code == 200, connect_resp.text
    body = connect_resp.json()
    assert body["connected"] is True
    assert body["portal_id"] == "123456"
    assert "pat-na1-test-token-value" not in json.dumps(body)

    props_resp = client.get(
        "/api/v1/integrations/hubspot/properties?object_type=companies",
        headers=headers,
    )
    assert props_resp.status_code == 200, props_resp.text
    assert len(props_resp.json()) == 2

    mappings_resp = client.get("/api/v1/integrations/hubspot/mappings", headers=headers)
    assert mappings_resp.status_code == 200
    assert len(mappings_resp.json()) >= 1

    save_resp = client.put(
        "/api/v1/integrations/hubspot/mappings",
        json={
            "mappings": [
                {
                    "source_field": "name",
                    "target_property": "name",
                    "direction": "outbound",
                    "is_required": True,
                }
            ]
        },
        headers=headers,
    )
    assert save_resp.status_code == 200
    assert len(save_resp.json()) == 1


def test_hubspot_sync_creates_then_updates_without_duplicates(client_and_db):
    client, session_factory = client_and_db
    headers, org_id, account_id = _seed_org_and_account(client, session_factory, approved=True)

    with session_factory() as db:
        conn = CrmConnection(
            organization_id=org_id,
            provider="hubspot",
            is_active=True,
            portal_id="999999",
            encrypted_credentials=encrypt_credentials({"access_token": "pat-test"}, get_settings()),
            metadata_json={"auth_mode": "private_app_token"},
        )
        db.add(conn)
        db.commit()

    created_companies: list[dict] = []
    updated_companies: list[dict] = []
    created_contacts: list[dict] = []
    updated_contacts: list[dict] = []
    associations: list[str] = []
    existing_company_id: str | None = None
    existing_contact_id: str | None = None

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal existing_company_id, existing_contact_id
        path = request.url.path
        if path == "/crm/v3/objects/companies/search":
            if existing_company_id:
                return httpx.Response(200, json={"results": [{"id": existing_company_id}]})
            return httpx.Response(200, json={"results": []})
        if path == "/crm/v3/objects/companies" and request.method == "POST":
            payload = json.loads(request.content.decode())
            created_companies.append(payload)
            existing_company_id = "hs-comp-101"
            return httpx.Response(
                201, json={"id": existing_company_id, "properties": payload["properties"]}
            )
        if path == "/crm/v3/objects/companies/hs-comp-101" and request.method == "PATCH":
            payload = json.loads(request.content.decode())
            updated_companies.append(payload)
            return httpx.Response(
                200, json={"id": "hs-comp-101", "properties": payload["properties"]}
            )
        if path == "/crm/v3/objects/contacts/search":
            if existing_contact_id:
                return httpx.Response(200, json={"results": [{"id": existing_contact_id}]})
            return httpx.Response(200, json={"results": []})
        if path == "/crm/v3/objects/contacts" and request.method == "POST":
            payload = json.loads(request.content.decode())
            created_contacts.append(payload)
            existing_contact_id = "hs-cont-202"
            return httpx.Response(
                201, json={"id": existing_contact_id, "properties": payload["properties"]}
            )
        if path == "/crm/v3/objects/contacts/hs-cont-202" and request.method == "PATCH":
            payload = json.loads(request.content.decode())
            updated_contacts.append(payload)
            return httpx.Response(
                200, json={"id": "hs-cont-202", "properties": payload["properties"]}
            )
        if "/associations/companies/" in path and request.method == "PUT":
            associations.append(path)
            return httpx.Response(200, json={})
        return httpx.Response(404, json={"message": f"Unexpected {request.method} {path}"})

    hs_client = HubSpotClient(
        access_token="pat-test",
        http_client=httpx.Client(
            base_url="https://api.hubapi.com", transport=httpx.MockTransport(handler)
        ),
    )

    with session_factory() as db:
        result1 = sync_approved_account_sync(
            db,
            organization_id=org_id,
            account_id=account_id,
            hubspot_client=hs_client,
        )
        assert result1.status == "success"
        assert result1.response_payload_json["hubspot_company_id"] == "hs-comp-101"
        assert len(created_companies) == 1
        assert len(created_contacts) == 1
        assert len(associations) == 1

        result2 = sync_approved_account_sync(
            db,
            organization_id=org_id,
            account_id=account_id,
            hubspot_client=hs_client,
        )
        assert result2.status == "success"
        assert len(created_companies) == 1
        assert len(updated_companies) == 1
        assert len(created_contacts) == 1
        assert len(updated_contacts) == 1

    logs_resp = client.get("/api/v1/crm-sync/logs", headers=headers)
    assert logs_resp.status_code == 200
    assert len(logs_resp.json()) >= 2


def test_hubspot_client_refreshes_token_on_401():
    refreshed_tokens: list[tuple[str, str | None]] = []
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth/v1/token":
            return httpx.Response(
                200,
                json={"access_token": "new-access-token", "refresh_token": "new-refresh-token"},
            )
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(401, json={"message": "Expired token"})
        assert request.headers.get("Authorization") == "Bearer new-access-token"
        return httpx.Response(200, json={"results": []})

    hs = HubSpotClient(
        access_token="expired-token",
        refresh_token="old-refresh-token",
        client_id="cid",
        client_secret="csec",
        on_token_refresh=lambda payload: refreshed_tokens.append(
            (payload["access_token"], payload.get("refresh_token"))
        ),
        http_client=httpx.Client(
            base_url="https://api.hubapi.com", transport=httpx.MockTransport(handler)
        ),
    )
    assert isinstance(hs.verify_connection(), dict)
    assert refreshed_tokens == [("new-access-token", "new-refresh-token")]


def test_hubspot_client_classifies_rate_limit_and_permanent_errors(client_and_db):
    client, session_factory = client_and_db
    _, org_id, account_id = _seed_org_and_account(client, session_factory, approved=True)

    with session_factory() as db:
        conn = CrmConnection(
            organization_id=org_id,
            provider="hubspot",
            is_active=True,
            encrypted_credentials=encrypt_credentials({"access_token": "pat-err"}, get_settings()),
            metadata_json={"auth_mode": "private_app_token"},
        )
        db.add(conn)
        db.commit()

    def rate_limit_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429, json={"message": "Rate limit exceeded"}, headers={"Retry-After": "1"}
        )

    hs_429 = HubSpotClient(
        access_token="pat-err",
        http_client=httpx.Client(
            base_url="https://api.hubapi.com",
            transport=httpx.MockTransport(rate_limit_handler),
        ),
    )
    with pytest.raises(HubSpotTransientError):
        hs_429.verify_connection()

    def permanent_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/crm/v3/objects/companies/search":
            return httpx.Response(200, json={"results": []})
        if request.url.path == "/crm/v3/objects/companies":
            return httpx.Response(400, json={"message": "Invalid property value"})
        return httpx.Response(400, json={"message": "Bad request"})

    hs_400 = HubSpotClient(
        access_token="pat-err",
        http_client=httpx.Client(
            base_url="https://api.hubapi.com",
            transport=httpx.MockTransport(permanent_handler),
        ),
    )
    with session_factory() as db:
        with pytest.raises(HubSpotPermanentError):
            sync_approved_account_sync(
                db,
                organization_id=org_id,
                account_id=account_id,
                hubspot_client=hs_400,
            )

        account = db.scalar(select(Account).where(Account.id == account_id))
        assert account is not None
        assert account.sync_status == "failed"
        log = db.scalar(
            select(CrmSyncLog)
            .where(CrmSyncLog.account_id == account.id)
            .order_by(CrmSyncLog.created_at.desc())
        )
        assert log is not None
        assert log.status == "failed"


@pytest.mark.skipif(
    not os.environ.get("HUBSPOT_TEST_ACCESS_TOKEN"),
    reason="HUBSPOT_TEST_ACCESS_TOKEN not configured",
)
def test_hubspot_live_sandbox_connection_smoke():
    token = os.environ["HUBSPOT_TEST_ACCESS_TOKEN"]
    hs = HubSpotClient(access_token=token)
    assert isinstance(hs.verify_connection(), dict)
    props = hs.fetch_properties("companies")
    assert len(props) > 0
