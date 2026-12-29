"""End-to-end backend user journey test: login -> import -> research -> approval -> CRM sync."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import encrypt_credentials
from app.database.models import Account, AiResearch, ApprovalRequest, CrmConnection, IcpProfile
from app.integrations.hubspot.client import (
    HubSpotClient,
    HubSpotPermanentError,
    HubSpotTransientError,
)
from app.integrations.xai.client import GrokCallResult, XaiValidationError
from app.modules.crm.service import sync_approved_account_sync
from app.modules.enrichment.service import enrich_account_sync
from app.modules.ingestion.service import process_import_batch_sync
from app.modules.research.schemas import GrokCompanyResearchOutput
from app.modules.research.service import run_company_research_sync
from app.modules.scoring.service import (
    evaluate_and_persist_account_score,
    seed_default_rules_for_profile,
)
from app.tests.conftest import make_clerk_jwt


def test_full_user_journey_login_to_hubspot_sync(client_and_db, monkeypatch):
    client, session_factory = client_and_db

    # 1. User authenticates via Clerk and creates an isolated workspace
    tok = make_clerk_jwt("journey_admin", "founder@journeycorp.io", "Journey Founder")
    org_resp = client.post(
        "/api/v1/organizations",
        json={"name": "Journey Corp"},
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert org_resp.status_code == 201, org_resp.text
    org_id = uuid.UUID(org_resp.json()["id"])
    headers = {"Authorization": f"Bearer {tok}", "X-Organization-Id": str(org_id)}

    # 2. Upload CSV and confirm column mapping -> run Celery import synchronously
    monkeypatch.setattr(
        "app.modules.ingestion.router.process_import_batch_task.delay",
        lambda *_args, **_kwargs: SimpleNamespace(id=f"celery-journey-{uuid.uuid4().hex[:8]}"),
    )
    csv_bytes = (
        b"company_name,domain,industry,country,employee_count,first_name,last_name,email,title\n"
        b"Apex Robotics,apexrobotics.example,Robotics,United States,220,"
        b"Ada,Lovelace,ada@apexrobotics.example,VP Operations\n"
    )
    upload_resp = client.post(
        "/api/v1/imports/upload",
        files={"file": ("prospects.csv", csv_bytes, "text/csv")},
        headers=headers,
    )
    assert upload_resp.status_code == 201, upload_resp.text
    batch_id = uuid.UUID(upload_resp.json()["batch_id"])

    exec_resp = client.post(
        f"/api/v1/imports/{batch_id}/confirm",
        json={
            "import_type": "combined",
            "duplicate_strategy": "skip",
            "column_mapping": {
                "company_name": "company_name",
                "domain": "domain",
                "industry": "industry",
                "country": "hq_country",
                "employee_count": "employee_count",
                "first_name": "first_name",
                "last_name": "last_name",
                "email": "email",
                "title": "title",
            },
        },
        headers=headers,
    )
    assert exec_resp.status_code == 200, exec_resp.text

    with session_factory() as db:
        batch = process_import_batch_sync(db, batch_id)
        assert batch.valid_rows == 1

        account = db.scalar(
            select(Account).where(
                Account.organization_id == org_id,
                Account.normalized_domain == "apexrobotics.example",
            )
        )
        assert account is not None
        account_id = account.id

        # 3. Enrich & score deterministically
        enrich_account_sync(db, organization_id=org_id, account_id=account_id)
        icp = IcpProfile(organization_id=org_id, name="Journey ICP", is_active=True)
        db.add(icp)
        db.flush()
        seed_default_rules_for_profile(db, org_id, icp)
        db.commit()

        score = evaluate_and_persist_account_score(
            db, organization_id=org_id, account=account, profile=icp
        )
        assert score.score >= 0

        # 4. Run AI Research (mocked xAI Grok client)
        fake_ai_payload = {
            "company_overview": "Apex Robotics builds autonomous warehouse pickers.",
            "business_model": "Hardware + recurring fleet SaaS",
            "target_customers": "3PL warehouses and enterprise fulfillment centers",
            "likely_operational_challenges": ["Scaling enterprise RevOps"],
            "potential_pain_points": ["Fragmented prospect data"],
            "buying_signals": [
                {
                    "signal_type": "hiring",
                    "title": "Hiring VP of Revenue Operations",
                    "summary": "Actively scaling revenue operations leadership.",
                    "confidence": "high",
                    "evidence_snippet": "Careers page lists VP RevOps",
                    "source_url": "https://apexrobotics.example/careers",
                }
            ],
            "icp_alignment_explanation": "Strong mid-market SaaS fit.",
            "suggested_outreach_angle": "Lead with automated HubSpot governance.",
            "relevant_decision_maker_roles": ["VP Operations"],
            "confidence_level": "high",
            "sources": [
                {
                    "title": "Apex Careers",
                    "url": "https://apexrobotics.example/careers",
                    "snippet": "VP RevOps opening",
                    "source_type": "web",
                }
            ],
            "research_limitations": [],
        }

        class FakeXaiClient:
            def research_company(self, *_args, **_kwargs) -> GrokCallResult:
                return GrokCallResult(
                    output=GrokCompanyResearchOutput(**fake_ai_payload),
                    model_name="grok-3",
                    prompt_version="v1.0",
                    token_usage={"total_tokens": 640},
                    latency_ms=320,
                )

        research = run_company_research_sync(
            db,
            organization_id=org_id,
            account_id=account_id,
            xai_client=FakeXaiClient(),
        )
        assert research.status == "completed"

        req = db.scalar(
            select(ApprovalRequest).where(
                ApprovalRequest.organization_id == org_id,
                ApprovalRequest.account_id == account_id,
            )
        )
        assert req is not None
        approval_id = req.id

    # 5. Human-in-the-loop approval via API
    approve_resp = client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        json={"action": "approved", "notes": "Verified research and ICP score."},
        headers=headers,
    )
    assert approve_resp.status_code == 200, approve_resp.text
    assert approve_resp.json()["status"] == "approved"

    # 6. HubSpot CRM Sync (mocked HubSpot transport)
    with session_factory() as db:
        db.add(
            CrmConnection(
                organization_id=org_id,
                provider="hubspot",
                is_active=True,
                portal_id="777888",
                encrypted_credentials=encrypt_credentials(
                    {"access_token": "pat-hs"}, get_settings()
                ),
                metadata_json={"auth_mode": "private_app_token"},
            )
        )
        db.commit()

        def hs_handler(request: httpx.Request) -> httpx.Response:
            p = request.url.path
            if p.endswith("/search"):
                return httpx.Response(200, json={"results": []})
            if p == "/crm/v3/objects/companies" and request.method == "POST":
                return httpx.Response(201, json={"id": "hs-comp-901"})
            if p == "/crm/v3/objects/contacts" and request.method == "POST":
                return httpx.Response(201, json={"id": "hs-cont-902"})
            if "/associations/companies/" in p and request.method == "PUT":
                return httpx.Response(200, json={})
            return httpx.Response(404, json={"message": "Not found"})

        hs_client = HubSpotClient(
            access_token="pat-hs",
            http_client=httpx.Client(
                base_url="https://api.hubapi.com", transport=httpx.MockTransport(hs_handler)
            ),
        )
        sync_log = sync_approved_account_sync(
            db, organization_id=org_id, account_id=account_id, hubspot_client=hs_client
        )
        assert sync_log.status == "success"

    # 7. Verify Activity Timeline, Audit Logs & Monitoring reflect the full journey
    act_resp = client.get("/api/v1/activity", headers=headers)
    assert act_resp.status_code == 200
    assert act_resp.json()["total"] >= 3

    aud_resp = client.get("/api/v1/audit-logs", headers=headers)
    assert aud_resp.status_code == 200
    actions = [i["action"] for i in aud_resp.json()["items"]]
    assert "approval.approved" in actions
    assert "crm.hubspot_sync_succeeded" in actions


def test_failure_paths_import_rejection_ai_and_hubspot_retry(client_and_db):
    client, session_factory = client_and_db

    tok = make_clerk_jwt("journey_fail_admin", "ops@failcorp.io", "Fail Ops")
    org_resp = client.post(
        "/api/v1/organizations",
        json={"name": "Failure Path Corp"},
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert org_resp.status_code == 201
    org_id = uuid.UUID(org_resp.json()["id"])
    headers = {"Authorization": f"Bearer {tok}", "X-Organization-Id": str(org_id)}

    # 1. Failed import: missing required company_name mapping -> 422
    bad_csv = b"domain,industry\nmissingname.example,SaaS\n"
    up_resp = client.post(
        "/api/v1/imports/upload",
        files={"file": ("bad.csv", bad_csv, "text/csv")},
        headers=headers,
    )
    assert up_resp.status_code == 201
    bad_batch_id = up_resp.json()["batch_id"]
    bad_confirm = client.post(
        f"/api/v1/imports/{bad_batch_id}/confirm",
        json={
            "import_type": "accounts",
            "duplicate_strategy": "skip",
            "column_mapping": {"domain": "domain"},
        },
        headers=headers,
    )
    assert bad_confirm.status_code == 422
    assert bad_confirm.json()["error"]["code"] == "MISSING_REQUIRED_MAPPING"

    # 2. Create account for AI failure & rejection tests
    acc_resp = client.post(
        "/api/v1/accounts",
        json={"name": "Rejection Target", "domain": "rejecttarget.example", "industry": "SaaS"},
        headers=headers,
    )
    assert acc_resp.status_code == 201
    account_id = uuid.UUID(acc_resp.json()["id"])

    # 3. AI failure: malformed output fails validation and creates NO approval request
    class BrokenXaiClient:
        def research_company(self, *_args, **_kwargs) -> GrokCallResult:
            raise XaiValidationError("Malformed JSON from xAI")

    with session_factory() as db:
        with pytest.raises(XaiValidationError):
            run_company_research_sync(
                db,
                organization_id=org_id,
                account_id=account_id,
                xai_client=BrokenXaiClient(),
            )
        failed_res = db.scalar(
            select(AiResearch).where(
                AiResearch.organization_id == org_id,
                AiResearch.account_id == account_id,
            )
        )
        assert failed_res is not None
        assert failed_res.status == "failed"
        assert (
            db.scalar(
                select(ApprovalRequest).where(
                    ApprovalRequest.organization_id == org_id,
                    ApprovalRequest.account_id == account_id,
                )
            )
            is None
        )

        # Create an approval request and reject it via API
        req = ApprovalRequest(
            organization_id=org_id,
            account_id=account_id,
            approval_type="crm_sync",
            status="pending_review",
            summary="Pending review for Rejection Target",
            proposed_changes_json={"name": "Rejection Target"},
        )
        db.add(req)
        db.add(
            CrmConnection(
                organization_id=org_id,
                provider="hubspot",
                is_active=True,
                portal_id="888999",
                encrypted_credentials=encrypt_credentials(
                    {"access_token": "pat-hs"}, get_settings()
                ),
                metadata_json={"auth_mode": "private_app_token"},
            )
        )
        db.commit()
        req_id = req.id

    # 4. Rejected approval blocks HubSpot CRM sync
    rej_resp = client.post(
        f"/api/v1/approvals/{req_id}/decision",
        json={"action": "rejected", "notes": "Insufficient buying signals."},
        headers=headers,
    )
    assert rej_resp.status_code == 200
    assert rej_resp.json()["status"] == "rejected"

    sync_blocked = client.post(
        "/api/v1/crm-sync/sync",
        json={"account_ids": [str(account_id)]},
        headers=headers,
    )
    assert sync_blocked.status_code == 422
    assert sync_blocked.json()["error"]["code"] == "APPROVAL_REQUIRED"

    # 5. HubSpot 429 transient error vs 400 permanent error
    hs_429 = HubSpotClient(
        access_token="pat-hs",
        http_client=httpx.Client(
            base_url="https://api.hubapi.com",
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(429, json={"message": "Rate limit"})
            ),
        ),
    )
    with pytest.raises(HubSpotTransientError):
        hs_429.verify_connection()

    hs_400 = HubSpotClient(
        access_token="pat-hs",
        http_client=httpx.Client(
            base_url="https://api.hubapi.com",
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(400, json={"message": "Bad property"})
            ),
        ),
    )
    with pytest.raises(HubSpotPermanentError):
        hs_400.create_company({"name": "Bad"})
