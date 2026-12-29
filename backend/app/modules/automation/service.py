import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.database.models import (
    Account,
    AuditLog,
    AutomationExecution,
    AutomationStep,
    AutomationWorkflow,
)
from app.modules.approvals.service import create_approval_request, verify_approval_for_crm_sync
from app.modules.audit.activity import record_activity_event
from app.modules.deduplication.service import scan_account_duplicates
from app.modules.enrichment.service import enrich_account_sync
from app.modules.normalization.utils import normalize_company_name, normalize_domain
from app.modules.scoring.service import recalculate_account_if_active_profile

MAX_WORKFLOW_DEPTH = 3


class AutomationTransientError(Exception):
    """Raised on transient step failures eligible for bounded exponential backoff retry."""


def _evaluate_conditions(account: Account | None, conditions: list[dict[str, Any]]) -> bool:
    if not conditions:
        return True
    if account is None:
        return False

    for cond in conditions:
        field = str(cond.get("field", ""))
        op = str(cond.get("op", "eq"))
        expected = cond.get("value")
        actual = getattr(account, field, None)

        if op == "eq" and actual != expected:
            return False
        if op == "neq" and actual == expected:
            return False
        if op == "gte" and (actual is None or float(actual) < float(expected)):
            return False
        if op == "lte" and (actual is None or float(actual) > float(expected)):
            return False
        if op == "contains" and (
            actual is None or str(expected).lower() not in str(actual).lower()
        ):
            return False
    return True


def _execute_action_step(
    db: Session,
    organization_id: uuid.UUID,
    step: AutomationStep,
    account: Account | None,
) -> str:
    """Execute a single sequential workflow action deterministically."""
    stype = step.step_type
    cfg = step.config_json or {}

    if cfg.get("simulate_transient_error"):
        raise AutomationTransientError("Simulated transient step error.")

    if stype == "normalize_record":
        if account is None:
            return "No account provided; skipped normalization."
        account.normalized_name = normalize_company_name(account.name)
        if account.domain:
            account.normalized_domain = normalize_domain(account.domain)
        db.flush()
        return f"Normalized account '{account.name}'."

    if stype == "deduplicate_record":
        matches = scan_account_duplicates(db, organization_id=organization_id)
        return f"Deduplication scan completed ({len(matches)} new candidate(s))."

    if stype == "enrich_account":
        if account is None:
            return "No account provided; skipped enrichment."
        hist = enrich_account_sync(db, organization_id=organization_id, account_id=account.id)
        return f"Enrichment status: {hist.status} ({hist.provider})."

    if stype == "calculate_icp_score":
        if account is None:
            return "No account provided; skipped ICP scoring."
        ls = recalculate_account_if_active_profile(db, organization_id, account.id)
        return f"ICP score calculated: {ls.score}/100." if ls else "No active ICP profile."

    if stype == "start_ai_research":
        if account is None:
            return "No account provided; skipped AI research."
        from app.core.config import get_settings
        from app.modules.research.service import run_company_research_sync

        if not get_settings().xai_api_key:
            raise AppError(
                code="XAI_NOT_CONFIGURED",
                message="Cannot run start_ai_research: XAI_API_KEY is not configured.",
                status_code=503,
            )
        res = run_company_research_sync(db, organization_id=organization_id, account_id=account.id)
        return f"AI research completed ({res.id})."

    if stype == "create_approval_request":
        if account is None:
            return "No account provided; skipped approval request."
        req = create_approval_request(
            db,
            organization_id=organization_id,
            account=account,
            approval_type="account_qualification_review",
            summary=f"Automated workflow '{step.workflow_id}' requested review.",
            commit=False,
        )
        return f"Created ApprovalRequest {req.id}."

    if stype == "send_notification":
        return f"Notification queued for channel '{cfg.get('channel', 'email')}'."

    if stype == "request_crm_sync":
        if account is None:
            return "No account provided; skipped CRM sync."
        verify_approval_for_crm_sync(db, organization_id, account)
        return f"CRM sync gate verified for '{account.name}'."

    raise ValueError(f"Unsupported automation step type: {stype}")


def execute_workflow_sync(
    db: Session,
    *,
    organization_id: uuid.UUID,
    execution_id: uuid.UUID,
) -> AutomationExecution:
    """Execute a workflow's steps sequentially with loop prevention & idempotent step tracking."""
    execution = db.scalar(
        select(AutomationExecution).where(
            AutomationExecution.id == execution_id,
            AutomationExecution.organization_id == organization_id,
        )
    )
    if execution is None:
        raise ValueError(f"AutomationExecution {execution_id} not found.")

    if execution.status == "completed":
        return execution

    workflow = db.scalar(
        select(AutomationWorkflow).where(
            AutomationWorkflow.id == execution.workflow_id,
            AutomationWorkflow.organization_id == organization_id,
            AutomationWorkflow.deleted_at.is_(None),
        )
    )
    if workflow is None:
        execution.status = "failed"
        execution.error_message = "Workflow not found."
        db.commit()
        return execution

    if not workflow.is_active:
        execution.status = "skipped"
        execution.error_message = "Workflow is paused."
        execution.finished_at = datetime.now(UTC)
        db.commit()
        return execution

    ctx = dict(execution.context_json or {})
    depth = int(ctx.get("depth", 0))
    visited = list(ctx.get("visited_workflow_ids", []))
    if depth >= MAX_WORKFLOW_DEPTH or str(workflow.id) in visited:
        execution.status = "failed"
        execution.error_message = "LOOP_PREVENTED: Recursive or deep workflow cycle blocked."
        execution.finished_at = datetime.now(UTC)
        db.commit()
        return execution

    account: Account | None = None
    if execution.account_id is not None:
        account = db.scalar(
            select(Account).where(
                Account.id == execution.account_id,
                Account.organization_id == organization_id,
                Account.deleted_at.is_(None),
            )
        )

    trigger_cfg = workflow.trigger_config_json or {}
    conditions = trigger_cfg.get("conditions", [])
    if not _evaluate_conditions(account, conditions):
        execution.status = "skipped"
        execution.error_message = "Trigger conditions not met."
        execution.finished_at = datetime.now(UTC)
        db.commit()
        return execution

    execution.status = "running"
    execution.started_at = execution.started_at or datetime.now(UTC)
    db.commit()

    steps = list(
        db.scalars(
            select(AutomationStep)
            .where(
                AutomationStep.workflow_id == workflow.id,
                AutomationStep.organization_id == organization_id,
            )
            .order_by(AutomationStep.step_order.asc())
        ).all()
    )

    step_results: list[dict[str, Any]] = list(ctx.get("step_results", []))
    completed_orders = {
        int(r["step_order"]) for r in step_results if r.get("status") == "completed"
    }

    try:
        for step in steps:
            if step.step_order in completed_orders:
                continue

            detail = _execute_action_step(db, organization_id, step, account)
            step_results.append(
                {
                    "step_order": step.step_order,
                    "step_type": step.step_type,
                    "status": "completed",
                    "detail": detail,
                    "executed_at": datetime.now(UTC).isoformat(),
                }
            )
            ctx["step_results"] = step_results
            execution.context_json = ctx
            db.commit()

        execution.status = "completed"
        execution.error_message = None
        execution.finished_at = datetime.now(UTC)
        db.add(
            AuditLog(
                organization_id=organization_id,
                actor_type="system",
                action="automation.execution_completed",
                resource_type="automation_execution",
                resource_id=execution.id,
                metadata_json={"workflow_id": str(workflow.id), "steps": len(steps)},
            )
        )
        db.commit()
        db.refresh(execution)
        return execution

    except Exception as exc:
        step_results.append(
            {
                "step_order": step.step_order,  # type: ignore[possibly-undefined]
                "step_type": step.step_type,  # type: ignore[possibly-undefined]
                "status": "failed",
                "detail": str(exc),
                "executed_at": datetime.now(UTC).isoformat(),
            }
        )
        ctx["step_results"] = step_results
        execution.context_json = ctx
        execution.status = "failed"
        execution.error_message = str(exc)
        execution.finished_at = datetime.now(UTC)
        record_activity_event(
            db,
            organization_id=organization_id,
            event_type="automation_triggered",
            title="Automation execution failed",
            description=f"Workflow '{workflow.name}' failed: {exc}",
            status="failed",
            actor_type="worker",
            account_id=execution.account_id,
            metadata={"execution_id": str(execution.id)},
        )
        db.commit()
        raise
