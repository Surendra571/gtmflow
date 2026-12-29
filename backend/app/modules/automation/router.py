import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.database.models import (
    Account,
    AutomationExecution,
    AutomationStep,
    AutomationWorkflow,
    BackgroundJob,
)
from app.database.session import get_db
from app.modules.audit.activity import record_activity_event
from app.modules.auth.context import AuthContext
from app.modules.auth.dependencies import (
    get_auth_context,
    require_permission,
    require_writable_org,
)
from app.modules.auth.permissions import Permission
from app.modules.automation.schemas import (
    ExecutionResponse,
    StepResultItem,
    TriggerWorkflowRequest,
    WorkflowCreateRequest,
    WorkflowResponse,
    WorkflowStepResponse,
)
from app.modules.automation.tasks import execute_workflow_task

router = APIRouter(prefix="/automations", tags=["automations"])


def _workflow_to_response(db: Session, wf: AutomationWorkflow) -> WorkflowResponse:
    steps = list(
        db.scalars(
            select(AutomationStep)
            .where(AutomationStep.workflow_id == wf.id)
            .order_by(AutomationStep.step_order.asc())
        ).all()
    )
    cfg = wf.trigger_config_json or {}
    return WorkflowResponse(
        id=str(wf.id),
        organization_id=str(wf.organization_id),
        name=wf.name,
        trigger_type=wf.trigger_type,
        conditions=cfg.get("conditions", []),
        retry_policy=cfg.get("retry_policy", {"max_retries": 3, "backoff_base_seconds": 2}),
        is_active=wf.is_active,
        steps=[
            WorkflowStepResponse(
                id=str(s.id),
                step_order=s.step_order,
                step_type=s.step_type,
                config_json=s.config_json,
            )
            for s in steps
        ],
        created_at=wf.created_at,
    )


def _exec_to_response(db: Session, ex: AutomationExecution) -> ExecutionResponse:
    wf_name = db.scalar(
        select(AutomationWorkflow.name).where(AutomationWorkflow.id == ex.workflow_id)
    )
    acc_name = (
        db.scalar(select(Account.name).where(Account.id == ex.account_id))
        if ex.account_id
        else None
    )
    ctx = ex.context_json or {}
    return ExecutionResponse(
        id=str(ex.id),
        workflow_id=str(ex.workflow_id),
        workflow_name=wf_name or "Unknown",
        account_id=str(ex.account_id) if ex.account_id else None,
        account_name=acc_name,
        status=ex.status,
        step_results=[StepResultItem(**r) for r in ctx.get("step_results", [])],
        error_message=ex.error_message,
        started_at=ex.started_at,
        finished_at=ex.finished_at,
        created_at=ex.created_at,
    )


@router.get("/workflows", response_model=list[WorkflowResponse])
def list_workflows(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[WorkflowResponse]:
    """List organization automation workflows."""
    wfs = list(
        db.scalars(
            select(AutomationWorkflow)
            .where(
                AutomationWorkflow.organization_id == ctx.organization.id,
                AutomationWorkflow.deleted_at.is_(None),
            )
            .order_by(desc(AutomationWorkflow.created_at))
        ).all()
    )
    return [_workflow_to_response(db, wf) for wf in wfs]


@router.post("/workflows", response_model=WorkflowResponse, status_code=status.HTTP_201_CREATED)
def create_workflow(
    payload: WorkflowCreateRequest,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ORG_MANAGE)),
    db: Session = Depends(get_db),
) -> WorkflowResponse:
    """Create a sequential GTM workflow (Administrator only)."""
    wf = AutomationWorkflow(
        organization_id=ctx.organization.id,
        name=payload.name.strip(),
        trigger_type=payload.trigger_type,
        trigger_config_json={
            "conditions": [c.model_dump() for c in payload.conditions],
            "retry_policy": payload.retry_policy.model_dump(),
        },
        is_active=payload.is_active,
    )
    db.add(wf)
    db.flush()

    for idx, step_in in enumerate(payload.steps, start=1):
        db.add(
            AutomationStep(
                organization_id=ctx.organization.id,
                workflow_id=wf.id,
                step_order=idx,
                step_type=step_in.step_type,
                config_json=step_in.config_json,
            )
        )

    db.commit()
    db.refresh(wf)
    return _workflow_to_response(db, wf)


@router.post("/workflows/{workflow_id}/pause", response_model=WorkflowResponse)
def pause_workflow(
    workflow_id: uuid.UUID,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ORG_MANAGE)),
    db: Session = Depends(get_db),
) -> WorkflowResponse:
    """Pause an active workflow (Administrator only)."""
    wf = db.scalar(
        select(AutomationWorkflow).where(
            AutomationWorkflow.id == workflow_id,
            AutomationWorkflow.organization_id == ctx.organization.id,
            AutomationWorkflow.deleted_at.is_(None),
        )
    )
    if wf is None:
        raise AppError(code="WORKFLOW_NOT_FOUND", message="Workflow not found.", status_code=404)
    wf.is_active = False
    db.commit()
    db.refresh(wf)
    return _workflow_to_response(db, wf)


@router.post("/workflows/{workflow_id}/resume", response_model=WorkflowResponse)
def resume_workflow(
    workflow_id: uuid.UUID,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ORG_MANAGE)),
    db: Session = Depends(get_db),
) -> WorkflowResponse:
    """Resume a paused workflow (Administrator only)."""
    wf = db.scalar(
        select(AutomationWorkflow).where(
            AutomationWorkflow.id == workflow_id,
            AutomationWorkflow.organization_id == ctx.organization.id,
            AutomationWorkflow.deleted_at.is_(None),
        )
    )
    if wf is None:
        raise AppError(code="WORKFLOW_NOT_FOUND", message="Workflow not found.", status_code=404)
    wf.is_active = True
    db.commit()
    db.refresh(wf)
    return _workflow_to_response(db, wf)


@router.post(
    "/workflows/{workflow_id}/trigger",
    response_model=ExecutionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def trigger_workflow(
    workflow_id: uuid.UUID,
    payload: TriggerWorkflowRequest = TriggerWorkflowRequest(),
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ACCOUNTS_ENRICH)),
    db: Session = Depends(get_db),
) -> ExecutionResponse:
    """Trigger a workflow execution via Celery."""
    wf = db.scalar(
        select(AutomationWorkflow).where(
            AutomationWorkflow.id == workflow_id,
            AutomationWorkflow.organization_id == ctx.organization.id,
            AutomationWorkflow.deleted_at.is_(None),
        )
    )
    if wf is None:
        raise AppError(code="WORKFLOW_NOT_FOUND", message="Workflow not found.", status_code=404)
    if not wf.is_active:
        raise AppError(
            code="WORKFLOW_PAUSED",
            message="Paused workflows cannot be triggered.",
            status_code=409,
        )

    if payload.account_id is not None:
        acc = db.scalar(
            select(Account.id).where(
                Account.id == payload.account_id,
                Account.organization_id == ctx.organization.id,
                Account.deleted_at.is_(None),
            )
        )
        if acc is None:
            raise AppError(code="ACCOUNT_NOT_FOUND", message="Account not found.", status_code=404)

    execution = AutomationExecution(
        organization_id=ctx.organization.id,
        workflow_id=wf.id,
        account_id=payload.account_id,
        status="queued",
        context_json={"idempotency_key": payload.idempotency_key, "depth": 0},
    )
    db.add(execution)
    db.flush()

    task_res = execute_workflow_task.delay(str(ctx.organization.id), str(execution.id))
    job = BackgroundJob(
        organization_id=ctx.organization.id,
        celery_task_id=str(task_res.id),
        job_type="automation",
        target_type="automation_execution",
        target_id=execution.id,
        status="queued",
        progress=0,
    )
    db.add(job)
    db.flush()

    record_activity_event(
        db,
        organization_id=ctx.organization.id,
        event_type="automation_triggered",
        title="Automation triggered",
        description=f"Triggered workflow '{wf.name}'.",
        status="running",
        actor_type="user",
        actor_id=ctx.user_profile.id if ctx.user_profile else None,
        account_id=payload.account_id,
        job_id=job.id,
        metadata={"workflow_id": str(wf.id), "execution_id": str(execution.id)},
    )
    db.commit()
    db.refresh(execution)
    return _exec_to_response(db, execution)


@router.get("/executions", response_model=list[ExecutionResponse])
def list_executions(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[ExecutionResponse]:
    """List workflow execution history with step-level logs."""
    rows = list(
        db.scalars(
            select(AutomationExecution)
            .where(AutomationExecution.organization_id == ctx.organization.id)
            .order_by(desc(AutomationExecution.created_at))
            .limit(50)
        ).all()
    )
    return [_exec_to_response(db, ex) for ex in rows]


@router.post("/executions/{execution_id}/retry", response_model=ExecutionResponse)
def retry_execution(
    execution_id: uuid.UUID,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ACCOUNTS_ENRICH)),
    db: Session = Depends(get_db),
) -> ExecutionResponse:
    """Safely retry a failed workflow execution (skips already-completed steps)."""
    ex = db.scalar(
        select(AutomationExecution).where(
            AutomationExecution.id == execution_id,
            AutomationExecution.organization_id == ctx.organization.id,
        )
    )
    if ex is None:
        raise AppError(
            code="EXECUTION_NOT_FOUND",
            message="Automation execution not found.",
            status_code=404,
        )
    if ex.status != "failed":
        raise AppError(
            code="RETRY_NOT_ALLOWED",
            message="Only failed executions can be retried.",
            status_code=409,
        )

    ex.status = "queued"
    ex.error_message = None
    task_res = execute_workflow_task.delay(str(ctx.organization.id), str(ex.id))
    record_activity_event(
        db,
        organization_id=ctx.organization.id,
        event_type="background_task_retried",
        title="Automation execution retried",
        description=f"Retried failed workflow execution {ex.id}.",
        status="running",
        actor_type="user",
        actor_id=ctx.user_profile.id if ctx.user_profile else None,
        account_id=ex.account_id,
        metadata={"execution_id": str(ex.id), "celery_task_id": str(task_res.id)},
    )
    db.commit()
    db.refresh(ex)
    return _exec_to_response(db, ex)
