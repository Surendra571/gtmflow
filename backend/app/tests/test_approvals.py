import json
import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.exceptions import AppError
from app.database.models import Account, ApprovalAction, ApprovalRequest, Organization, UserProfile
from app.integrations.xai.client import XaiGrokClient
from app.modules.approvals.service import verify_approval_for_crm_sync
from app.modules.research.service import run_company_research_sync
from app.tests.conftest import make_clerk_jwt


def test_ai_research_creates_approval_and_enforces_rbac_and_snapshot_integrity(
    client_and_db: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = client_and_db

    # Setup Org A with Admin, GTM Ops Manager, and Sales Rep
    admin_tok = make_clerk_jwt("apr_admin", "admin@apr.example", "Alex Admin")
    org_id = client.post(
        "/api/v1/organizations",
        json={"name": "Approval Org A"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    ).json()["id"]
    admin_headers = {"Authorization": f"Bearer {admin_tok}", "X-Organization-Id": org_id}

    client.post(
        "/api/v1/organizations/current/invitations",
        json={"email": "ops@apr.example", "full_name": "Jordan Ops", "role": "gtm_ops_manager"},
        headers=admin_headers,
    )
    client.post(
        "/api/v1/organizations/current/invitations",
        json={"email": "rep@apr.example", "full_name": "Sam Rep", "role": "sales_rep"},
        headers=admin_headers,
    )

    with session_factory() as db:
        db.query(UserProfile).filter_by(email="ops@apr.example").one().clerk_user_id = "apr_ops"
        db.query(UserProfile).filter_by(email="rep@apr.example").one().clerk_user_id = "apr_rep"
        # Also create isolated Demo org
        db.add(Organization(name="Demo", slug="demo-apr", is_demo=True))
        db.commit()

    ops_headers = {
        "Authorization": f"Bearer {make_clerk_jwt('apr_ops', 'ops@apr.example')}",
        "X-Organization-Id": org_id,
    }
    rep_headers = {
        "Authorization": f"Bearer {make_clerk_jwt('apr_rep', 'rep@apr.example')}",
        "X-Organization-Id": org_id,
    }

    # Org B for cross-tenant test
    tok_b = make_clerk_jwt("apr_b", "b@aprb.example", "Admin B")
    org_b = client.post(
        "/api/v1/organizations",
        json={"name": "Approval Org B"},
        headers={"Authorization": f"Bearer {tok_b}"},
    ).json()["id"]
    headers_b = {"Authorization": f"Bearer {tok_b}", "X-Organization-Id": org_b}

    # Create account & run AI research -> auto-creates pending ApprovalRequest
    acc = client.post(
        "/api/v1/accounts",
        json={"name": "Northstar AI", "domain": "northstar.example", "industry": "B2B SaaS"},
        headers=ops_headers,
    ).json()

    valid_json = json.dumps(
        {
            "company_overview": "Freight SaaS",
            "business_model": "B2B SaaS",
            "target_customers": "3PLs",
            "likely_operational_challenges": [],
            "potential_pain_points": [],
            "buying_signals": [],
            "icp_alignment_explanation": "Good fit",
            "suggested_outreach_angle": "Lead with automation",
            "relevant_decision_maker_roles": ["VP RevOps"],
            "confidence_level": "high",
            "sources": [],
            "research_limitations": [],
        }
    )
    fake_openai = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=lambda **_kw: SimpleNamespace(
                    choices=[SimpleNamespace(message=SimpleNamespace(content=valid_json))],
                    usage=SimpleNamespace(prompt_tokens=10, completion_tokens=20, total_tokens=30),
                )
            )
        )
    )
    xai = XaiGrokClient("k", "https://api.x.ai/v1", "grok-3", openai_client=fake_openai)

    with session_factory() as db:
        run_company_research_sync(db, uuid.UUID(org_id), uuid.UUID(acc["id"]), xai_client=xai)

    inbox = client.get("/api/v1/approvals", params={"status": "pending"}, headers=ops_headers)
    assert inbox.status_code == 200
    assert inbox.json()["total"] == 1
    req_id = inbox.json()["items"][0]["id"]

    # Cross-tenant isolation -> 404
    assert client.get(f"/api/v1/approvals/{req_id}", headers=headers_b).status_code == 404

    # Sales Rep & Demo Mode cannot approve -> 403
    assert (
        client.post(
            f"/api/v1/approvals/{req_id}/decision",
            json={"action": "approved"},
            headers=rep_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/approvals/{req_id}/decision",
            json={"action": "approved"},
            headers={"X-Demo-Mode": "true"},
        ).status_code
        == 403
    )

    # Reject / changes_requested without reason -> 422 REASON_REQUIRED
    no_reason = client.post(
        f"/api/v1/approvals/{req_id}/decision",
        json={"action": "rejected", "notes": "   "},
        headers=ops_headers,
    )
    assert no_reason.status_code == 422
    assert no_reason.json()["error"]["code"] == "REASON_REQUIRED"

    # Request changes with reason -> transitions to changes_requested
    chg = client.post(
        f"/api/v1/approvals/{req_id}/decision",
        json={"action": "changes_requested", "notes": "Verify HQ country first."},
        headers=ops_headers,
    )
    assert chg.status_code == 200
    assert chg.json()["status"] == "changes_requested"

    # Approve -> transitions to approved & records immutable ApprovalAction
    apr = client.post(
        f"/api/v1/approvals/{req_id}/decision",
        json={"action": "approved", "notes": "Verified and ready for HubSpot."},
        headers=ops_headers,
    )
    assert apr.status_code == 200
    assert apr.json()["status"] == "approved"
    assert apr.json()["crm_sync_eligible"] is True

    # Repeated/conflicting decision -> 409 APPROVAL_ALREADY_DECIDED
    conflict = client.post(
        f"/api/v1/approvals/{req_id}/decision",
        json={"action": "rejected", "notes": "Too late"},
        headers=admin_headers,
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "APPROVAL_ALREADY_DECIDED"

    # Immutable history has 2 actions
    detail = client.get(f"/api/v1/approvals/{req_id}", headers=ops_headers).json()
    assert len(detail["history"]) == 2
    assert detail["ai_research"]["overview"] == "Freight SaaS"

    # Verify CRM sync gate succeeds, and detects silent tampering if account mutates
    with session_factory() as db:
        assert db.query(ApprovalAction).count() == 2
        assert db.query(ApprovalRequest).count() == 1
        acc_db = db.get(Account, uuid.UUID(acc["id"]))
        assert acc_db is not None
        verify_approval_for_crm_sync(db, uuid.UUID(org_id), acc_db)

        # Silent mutation invalidates approved snapshot hash!
        acc_db.name = "Tampered Name"
        db.commit()
        with pytest.raises(AppError) as exc_info:
            verify_approval_for_crm_sync(db, uuid.UUID(org_id), acc_db)
        assert exc_info.value.code == "APPROVAL_STALE"
