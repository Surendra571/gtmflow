"""Tests for webhook signature verification, deduplication, audit redaction, and monitoring."""

from __future__ import annotations

import hashlib
import hmac
import json
import uuid

from sqlalchemy import select

from app.core.config import get_settings
from app.database.models import ActivityEvent, AiAgentRun, ImportBatch, WebhookEvent
from app.modules.audit.redaction import redact_sensitive_data
from app.modules.audit.service import record_audit_log
from app.modules.webhooks.service import process_webhook_event_sync
from app.tests.conftest import make_clerk_jwt


def _create_org_headers(client, label: str) -> tuple[dict[str, str], uuid.UUID]:
    tok = make_clerk_jwt(
        sub=f"user_mon_{label}_{uuid.uuid4().hex[:6]}",
        email=f"{label}@monitoringtest.dev",
        full_name="Monitoring Tester",
    )
    resp = client.post(
        "/api/v1/organizations",
        json={"name": f"Monitoring Org {label}"},
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert resp.status_code == 201, resp.text
    org_id = resp.json()["id"]
    return {"Authorization": f"Bearer {tok}", "X-Organization-Id": org_id}, uuid.UUID(org_id)


def test_webhook_signature_verification_dedup_and_idempotency(client_and_db, monkeypatch):
    client, session_factory = client_and_db
    headers, org_id = _create_org_headers(client, "wh")

    monkeypatch.setenv("HUBSPOT_WEBHOOK_SECRET", "hs-test-secret-123")
    get_settings.cache_clear()

    dispatched: list[str] = []
    monkeypatch.setattr(
        "app.workers.celery_app.celery_app.send_task",
        lambda task_name, *, kwargs, task_id, headers: dispatched.append(task_id),
    )

    payload_dict = {
        "eventId": "evt_hs_9001",
        "subscriptionType": "company.propertyChange",
        "organization_id": str(org_id),
        "api_key": "should-be-redacted",
    }
    raw_body = json.dumps(payload_dict).encode("utf-8")

    # 1. Invalid signature is rejected with 401
    bad_resp = client.post(
        "/api/v1/webhooks/hubspot",
        content=raw_body,
        headers={"Content-Type": "application/json", "X-HubSpot-Signature-256": "invalid"},
    )
    assert bad_resp.status_code == 401
    assert bad_resp.json()["error"]["code"] == "INVALID_WEBHOOK_SIGNATURE"

    # 2. Valid signature is accepted, stored, and queued
    valid_sig = hmac.new(b"hs-test-secret-123", raw_body, hashlib.sha256).hexdigest()
    ok_resp = client.post(
        "/api/v1/webhooks/hubspot",
        content=raw_body,
        headers={"Content-Type": "application/json", "X-HubSpot-Signature-256": valid_sig},
    )
    assert ok_resp.status_code == 202, ok_resp.text
    body = ok_resp.json()
    assert body["deduplicated"] is False
    assert len(dispatched) == 1

    # 3. Duplicate delivery is deduplicated without re-queueing
    dup_resp = client.post(
        "/api/v1/webhooks/hubspot",
        content=raw_body,
        headers={"Content-Type": "application/json", "X-HubSpot-Signature-256": valid_sig},
    )
    assert dup_resp.status_code == 202
    assert dup_resp.json()["deduplicated"] is True
    assert len(dispatched) == 1

    # 4. Async processing executes once and prevents repeated side effects on replay
    event_id = uuid.UUID(body["event_id"])
    with session_factory() as db:
        ev = process_webhook_event_sync(db, event_id)
        assert ev.status == "processed"
        assert ev.payload_json["api_key"] == "[REDACTED]"

        # Replay call does not create a second ActivityEvent
        process_webhook_event_sync(db, event_id)
        activities = list(
            db.scalars(select(ActivityEvent).where(ActivityEvent.organization_id == org_id)).all()
        )
        assert len(activities) == 1

    # 5. Tenant-scoped webhook event list
    list_resp = client.get("/api/v1/webhooks/events", headers=headers)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1
    assert list_resp.json()[0]["status"] == "processed"

    get_settings.cache_clear()


def test_audit_log_redaction_immutability_and_tenant_isolation(client_and_db):
    client, session_factory = client_and_db
    headers_a, org_a = _create_org_headers(client, "aud_a")
    headers_b, _ = _create_org_headers(client, "aud_b")

    # Verify redaction helper
    redacted = redact_sensitive_data(
        {
            "access_token": "pat-secret-xyz",
            "password": "my-password",
            "email": "alice@example.com",
            "note": "Authorization: Bearer tok_12345",
        }
    )
    assert redacted["access_token"] == "[REDACTED]"
    assert redacted["password"] == "[REDACTED]"
    assert redacted["email"] == "al***@example.com"
    assert "tok_12345" not in redacted["note"]

    # Account creation records an audit log
    acc_resp = client.post(
        "/api/v1/accounts",
        json={"name": "Audit Corp", "domain": "auditcorp.io"},
        headers=headers_a,
    )
    assert acc_resp.status_code == 201

    with session_factory() as db:
        record_audit_log(
            db,
            organization_id=org_a,
            action="integration.configured",
            resource_type="crm_connection",
            metadata={"api_key": "secret-val", "provider": "hubspot"},
        )
        db.commit()

    # Org A sees redacted audit logs
    resp_a = client.get("/api/v1/audit-logs", headers=headers_a)
    assert resp_a.status_code == 200
    actions = [item["action"] for item in resp_a.json()["items"]]
    assert "account.created" in actions
    assert "integration.configured" in actions
    int_item = next(i for i in resp_a.json()["items"] if i["action"] == "integration.configured")
    assert int_item["metadata_json"]["api_key"] == "[REDACTED]"

    # Org B cannot see Org A's audit logs
    resp_b = client.get("/api/v1/audit-logs", headers=headers_b)
    assert resp_b.status_code == 200
    assert resp_b.json()["total"] == 0

    # Audit history is append-only (no PUT/PATCH/DELETE allowed)
    log_id = resp_a.json()["items"][0]["id"]
    assert client.delete(f"/api/v1/audit-logs/{log_id}", headers=headers_a).status_code in (
        404,
        405,
    )
    assert client.patch(f"/api/v1/audit-logs/{log_id}", json={}, headers=headers_a).status_code in (
        404,
        405,
    )


def test_monitoring_summary_and_readiness_endpoint(client_and_db, monkeypatch):
    client, session_factory = client_and_db
    headers, org_id = _create_org_headers(client, "mon")

    with session_factory() as db:
        db.add(
            ImportBatch(
                organization_id=org_id,
                filename="leads.csv",
                r2_object_key="imports/test/leads.csv",
                status="completed",
                total_rows=10,
                valid_rows=9,
                error_rows=1,
            )
        )
        db.add(
            AiAgentRun(
                organization_id=org_id,
                agent_type="company_research",
                status="completed",
                output_json={"latency_ms": 420, "total_tokens": 1500},
            )
        )
        db.add(
            WebhookEvent(
                organization_id=org_id,
                provider="hubspot",
                external_event_id="evt_err_1",
                event_type="deal.update",
                payload_json={},
                status="failed",
                error_message="Transient failure with Bearer secret_abc",
            )
        )
        db.commit()

    monkeypatch.setattr("app.api_health.check_database_connection", lambda: True)
    ready = client.get("/api/v1/health/ready")
    assert ready.status_code == 200
    assert ready.json()["database"] == "connected"
    assert ready.json()["redis"] in ("connected", "unreachable")

    mon = client.get("/api/v1/monitoring/summary", headers=headers)
    assert mon.status_code == 200, mon.text
    data = mon.json()
    assert data["imports"]["total_batches"] == 1
    assert data["imports"]["total_valid_rows"] == 9
    assert data["ai_research"]["avg_latency_ms"] == 420.0
    assert data["ai_research"]["total_tokens"] == 1500
    assert len(data["integration_errors"]) == 1
    assert "secret_abc" not in data["integration_errors"][0]["message"]
