"""Tests for GTMFlow's public fictional demo environment, idempotent seeding, and reset."""

from __future__ import annotations

from sqlalchemy import func, select

from app.database.models import (
    Account,
    ActivityEvent,
    AiAgentRun,
    AiResearch,
    AiResearchSource,
    ApprovalAction,
    ApprovalRequest,
    AutomationExecution,
    AutomationStep,
    AutomationWorkflow,
    BackgroundJob,
    BuyingSignal,
    Contact,
    CrmFieldMapping,
    CrmSyncLog,
    IcpProfile,
    LeadScore,
    ScoringRule,
)
from app.modules.demo.seed import FIVE_FICTIONAL_BUSINESSES, seed_demo_environment
from app.tests.conftest import make_clerk_jwt


def test_demo_seed_idempotency_record_counts_and_public_access(client_and_db):
    client, session_factory = client_and_db

    with session_factory() as db:
        seed_demo_environment(db, reset=False)
        # Running a second time must be idempotent without duplicate records
        second = seed_demo_environment(db, reset=False)
        assert second.get("already_seeded") == 1

        total_records = 0
        for model in (
            Account,
            Contact,
            IcpProfile,
            ScoringRule,
            LeadScore,
            BuyingSignal,
            AiResearch,
            AiResearchSource,
            AiAgentRun,
            ApprovalRequest,
            ApprovalAction,
            ActivityEvent,
            AutomationWorkflow,
            AutomationStep,
            AutomationExecution,
            CrmFieldMapping,
            CrmSyncLog,
            BackgroundJob,
        ):
            total_records += int(db.scalar(select(func.count(model.id))) or 0)
        assert 200 <= total_records <= 300

    # Public overview works without authentication
    ov = client.get("/api/v1/demo/overview")
    assert ov.status_code == 200, ov.text
    ov_data = ov.json()
    assert ov_data["available"] is True
    assert ov_data["is_fictional"] is True
    assert ov_data["read_only"] is True
    names = {b["name"]: (b["industry"], b["employee_count"]) for b in ov_data["businesses"]}
    for expected in FIVE_FICTIONAL_BUSINESSES:
        assert names[expected["name"]] == (expected["industry"], expected["employee_count"])

    # Visitors can browse accounts and workflows in Demo Mode without signing in
    acc_resp = client.get("/api/v1/accounts", headers={"X-Demo-Mode": "true"})
    assert acc_resp.status_code == 200
    assert acc_resp.json()["total"] == 20

    # Demo Mode is strictly read-only
    mut_resp = client.post(
        "/api/v1/accounts",
        json={"name": "Unauthorized Demo Edit", "domain": "nope.example"},
        headers={"X-Demo-Mode": "true"},
    )
    assert mut_resp.status_code == 403
    assert mut_resp.json()["error"]["code"] == "DEMO_READ_ONLY"


def test_demo_isolation_and_admin_only_reset(client_and_db):
    client, session_factory = client_and_db

    with session_factory() as db:
        seed_demo_environment(db, reset=False)

    # Real customer creates their own isolated workspace via Clerk
    admin_tok = make_clerk_jwt("demo_admin_1", "admin@realcust.dev", "Real Admin")
    org_resp = client.post(
        "/api/v1/organizations",
        json={"name": "Real Customer Corp"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert org_resp.status_code == 201
    real_org_id = org_resp.json()["id"]
    real_headers = {"Authorization": f"Bearer {admin_tok}", "X-Organization-Id": real_org_id}

    real_acc = client.post(
        "/api/v1/accounts",
        json={"name": "Confidential Real Prospect", "domain": "realprospect.com"},
        headers=real_headers,
    )
    assert real_acc.status_code == 201

    # Demo visitors must NEVER see real customer data
    demo_accounts = client.get("/api/v1/accounts?page_size=50", headers={"X-Demo-Mode": "true"})
    assert demo_accounts.status_code == 200
    demo_names = [a["name"] for a in demo_accounts.json()["items"]]
    assert "Confidential Real Prospect" not in demo_names

    # Demo visitors cannot reset the demo environment
    assert client.post("/api/v1/demo/reset", headers={"X-Demo-Mode": "true"}).status_code == 403

    # Authenticated Administrator can safely reset ONLY the demo org
    reset_resp = client.post("/api/v1/demo/reset", headers=real_headers)
    assert reset_resp.status_code == 200, reset_resp.text
    assert reset_resp.json()["reset"] is True

    # Real customer data remains untouched after demo reset
    real_list = client.get("/api/v1/accounts", headers=real_headers)
    assert real_list.status_code == 200
    assert real_list.json()["total"] == 1
    assert real_list.json()["items"][0]["name"] == "Confidential Real Prospect"
