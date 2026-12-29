import uuid
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.database.models import ApprovalRequest, AutomationExecution, UserProfile
from app.modules.automation.service import AutomationTransientError, execute_workflow_sync
from app.tests.conftest import make_clerk_jwt


def test_workflow_rbac_sequential_execution_loop_prevention_and_retry(
    client_and_db: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = client_and_db

    admin_tok = make_clerk_jwt("wf_admin", "admin@wf.example", "Alex Admin")
    org_id = client.post(
        "/api/v1/organizations",
        json={"name": "Workflow Org"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    ).json()["id"]
    admin_headers = {"Authorization": f"Bearer {admin_tok}", "X-Organization-Id": org_id}

    client.post(
        "/api/v1/organizations/current/invitations",
        json={"email": "ops@wf.example", "full_name": "Jordan Ops", "role": "gtm_ops_manager"},
        headers=admin_headers,
    )
    with session_factory() as db:
        db.query(UserProfile).filter_by(email="ops@wf.example").one().clerk_user_id = "wf_ops"
        db.commit()
    ops_headers = {
        "Authorization": f"Bearer {make_clerk_jwt('wf_ops', 'ops@wf.example')}",
        "X-Organization-Id": org_id,
    }

    # Seed ICP profile & account
    client.post(
        "/api/v1/scoring/profiles",
        json={"name": "Core ICP", "is_active": True, "seed_defaults": True},
        headers=admin_headers,
    )
    acc = client.post(
        "/api/v1/accounts",
        json={
            "name": "Northstar Automation, Inc.",
            "domain": "northstar.example",
            "industry": "B2B SaaS",
            "employee_count": 200,
            "hq_country": "United States",
        },
        headers=admin_headers,
    ).json()

    # Non-admin (GTM Ops Manager) cannot create workflow -> 403
    forbidden = client.post(
        "/api/v1/automations/workflows",
        json={
            "name": "Unauthorized",
            "trigger_type": "new_account_imported",
            "steps": [{"step_type": "normalize_record"}],
        },
        headers=ops_headers,
    )
    assert forbidden.status_code == 403

    # Admin creates sequential workflow
    wf = client.post(
        "/api/v1/automations/workflows",
        json={
            "name": "Import -> Normalize -> Score -> Approval",
            "trigger_type": "new_account_imported",
            "conditions": [{"field": "hq_country", "op": "eq", "value": "United States"}],
            "retry_policy": {"max_retries": 3, "backoff_base_seconds": 2},
            "steps": [
                {"step_type": "normalize_record"},
                {"step_type": "calculate_icp_score"},
                {"step_type": "create_approval_request"},
            ],
        },
        headers=admin_headers,
    )
    assert wf.status_code == 201
    wf_id = wf.json()["id"]
    assert len(wf.json()["steps"]) == 3

    # Trigger workflow
    with patch("app.modules.automation.router.execute_workflow_task") as mock_task:
        mock_task.delay.return_value = SimpleNamespace(id="cel-wf-1")
        trig = client.post(
            f"/api/v1/automations/workflows/{wf_id}/trigger",
            json={"account_id": acc["id"]},
            headers=ops_headers,
        )
        assert trig.status_code == 202
        exec_id = trig.json()["id"]

    # Execute sequentially
    with session_factory() as db:
        ex = execute_workflow_sync(
            db,
            organization_id=uuid.UUID(org_id),
            execution_id=uuid.UUID(exec_id),
        )
        assert ex.status == "completed"
        assert len(ex.context_json["step_results"]) == 3
        assert db.query(ApprovalRequest).count() == 1

        # Loop prevention: re-visiting same workflow_id in context blocks execution
        loop_ex = AutomationExecution(
            organization_id=uuid.UUID(org_id),
            workflow_id=uuid.UUID(wf_id),
            account_id=uuid.UUID(acc["id"]),
            status="queued",
            context_json={"visited_workflow_ids": [wf_id], "depth": 1},
        )
        db.add(loop_ex)
        db.commit()
        res_loop = execute_workflow_sync(
            db,
            organization_id=uuid.UUID(org_id),
            execution_id=loop_ex.id,
        )
        assert res_loop.status == "failed"
        assert "LOOP_PREVENTED" in (res_loop.error_message or "")

    # Pause & Resume workflow
    assert (
        client.post(f"/api/v1/automations/workflows/{wf_id}/pause", headers=admin_headers).json()[
            "is_active"
        ]
        is False
    )
    assert (
        client.post(
            f"/api/v1/automations/workflows/{wf_id}/trigger",
            json={"account_id": acc["id"]},
            headers=ops_headers,
        ).status_code
        == 409
    )
    assert (
        client.post(f"/api/v1/automations/workflows/{wf_id}/resume", headers=admin_headers).json()[
            "is_active"
        ]
        is True
    )

    # Transient failure & idempotent retry (skips step 1 on retry)
    wf_fail = client.post(
        "/api/v1/automations/workflows",
        json={
            "name": "Retryable Workflow",
            "trigger_type": "enrichment_completed",
            "steps": [
                {"step_type": "normalize_record"},
                {
                    "step_type": "send_notification",
                    "config_json": {"simulate_transient_error": True},
                },
            ],
        },
        headers=admin_headers,
    ).json()

    with patch("app.modules.automation.router.execute_workflow_task") as mock_task:
        mock_task.delay.return_value = SimpleNamespace(id="cel-wf-fail")
        trig_f = client.post(
            f"/api/v1/automations/workflows/{wf_fail['id']}/trigger",
            json={"account_id": acc["id"]},
            headers=ops_headers,
        ).json()

    with session_factory() as db, pytest.raises(AutomationTransientError):
        execute_workflow_sync(
            db,
            organization_id=uuid.UUID(org_id),
            execution_id=uuid.UUID(trig_f["id"]),
        )

    # Clear transient error flag on step 2 & retry via API
    with session_factory() as db:
        from app.database.models import AutomationStep

        step2 = (
            db.query(AutomationStep)
            .filter_by(workflow_id=uuid.UUID(wf_fail["id"]), step_order=2)
            .one()
        )
        step2.config_json = {"channel": "email"}
        db.commit()

    with patch("app.modules.automation.router.execute_workflow_task") as mock_task:
        mock_task.delay.return_value = SimpleNamespace(id="cel-wf-retry")
        ret = client.post(
            f"/api/v1/automations/executions/{trig_f['id']}/retry",
            headers=ops_headers,
        )
        assert ret.status_code == 200

    with session_factory() as db:
        ex_retried = execute_workflow_sync(
            db,
            organization_id=uuid.UUID(org_id),
            execution_id=uuid.UUID(trig_f["id"]),
        )
        assert ex_retried.status == "completed"
