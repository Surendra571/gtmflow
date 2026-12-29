from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.tests.conftest import make_clerk_jwt


def test_activity_center_records_real_events_filters_and_isolates_tenants(
    client_and_db: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = client_and_db

    token_a = make_clerk_jwt("act_a", "a@act.example", "Admin A")
    org_a = client.post(
        "/api/v1/organizations",
        json={"name": "Activity Org A"},
        headers={"Authorization": f"Bearer {token_a}"},
    ).json()["id"]
    headers_a = {"Authorization": f"Bearer {token_a}", "X-Organization-Id": org_a}

    token_b = make_clerk_jwt("act_b", "b@actb.example", "Admin B")
    org_b = client.post(
        "/api/v1/organizations",
        json={"name": "Activity Org B"},
        headers={"Authorization": f"Bearer {token_b}"},
    ).json()["id"]
    headers_b = {"Authorization": f"Bearer {token_b}", "X-Organization-Id": org_b}

    # Create ICP profile & account in Org A
    client.post(
        "/api/v1/scoring/profiles",
        json={"name": "Core ICP", "is_active": True, "seed_defaults": True},
        headers=headers_a,
    )
    acc = client.post(
        "/api/v1/accounts",
        json={
            "name": "Northstar Activity",
            "domain": "northstar.example",
            "industry": "B2B SaaS",
            "employee_count": 200,
            "hq_country": "United States",
        },
        headers=headers_a,
    ).json()

    # 1. Trigger ICP scoring -> emits icp_scoring event
    eval_res = client.post(f"/api/v1/scoring/accounts/{acc['id']}/evaluate", headers=headers_a)
    assert eval_res.status_code == 200

    # 2. Trigger enrichment -> emits enrichment_started event with job_id
    with patch("app.modules.enrichment.router.enrich_account_task") as mock_task:
        mock_task.delay.return_value = SimpleNamespace(id="cel-act-1")
        enr_res = client.post(f"/api/v1/enrichment/accounts/{acc['id']}", headers=headers_a)
        assert enr_res.status_code == 202

    # List all events for Org A
    all_res = client.get("/api/v1/activity", headers=headers_a)
    assert all_res.status_code == 200
    body = all_res.json()
    assert body["total"] >= 2
    types = {e["event_type"] for e in body["items"]}
    assert "icp_scoring" in types
    assert "enrichment_started" in types

    # Filter by event_type
    filtered = client.get(
        "/api/v1/activity",
        params={"event_type": "enrichment_started", "account_id": acc["id"]},
        headers=headers_a,
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["job_id"] is not None

    # Account-specific activity history
    acc_hist = client.get(f"/api/v1/activity/accounts/{acc['id']}", headers=headers_a)
    assert acc_hist.status_code == 200
    assert acc_hist.json()["total"] >= 2

    # Cross-tenant isolation: Org B sees 0 events and gets 404 on Org A's account history
    org_b_events = client.get("/api/v1/activity", headers=headers_b).json()
    assert org_b_events["total"] == 0
    assert (
        client.get(f"/api/v1/activity/accounts/{acc['id']}", headers=headers_b).status_code == 404
    )
