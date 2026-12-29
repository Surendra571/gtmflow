import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.database.models import Account, AiResearch, BackgroundJob
from app.database.session import get_db
from app.modules.audit.activity import record_activity_event
from app.modules.auth.context import AuthContext
from app.modules.auth.dependencies import (
    get_auth_context,
    require_permission,
    require_writable_org,
)
from app.modules.auth.permissions import Permission
from app.modules.research.schemas import (
    GrokCompanyResearchOutput,
    ResearchDetailResponse,
    ResearchHistoryItemResponse,
    ResearchStatusResponse,
    ResearchTriggerResponse,
)
from app.modules.research.tasks import run_company_research_task

router = APIRouter(prefix="/research", tags=["research"])


def _ensure_xai_configured() -> None:
    settings = get_settings()
    if not settings.xai_api_key:
        raise AppError(
            code="XAI_NOT_CONFIGURED",
            message="xAI Grok API key (XAI_API_KEY) is not configured on the server.",
            status_code=503,
        )


@router.post(
    "/accounts/{account_id}",
    response_model=ResearchTriggerResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def trigger_company_research(
    account_id: uuid.UUID,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.RESEARCH_RUN)),
    db: Session = Depends(get_db),
) -> ResearchTriggerResponse:
    """Queue xAI Grok company research for an organization account."""
    _ensure_xai_configured()

    account = db.scalar(
        select(Account).where(
            Account.id == account_id,
            Account.organization_id == ctx.organization.id,
            Account.deleted_at.is_(None),
        )
    )
    if account is None:
        raise AppError(code="ACCOUNT_NOT_FOUND", message="Account not found.", status_code=404)

    task_res = run_company_research_task.delay(str(ctx.organization.id), str(account.id))
    job = BackgroundJob(
        organization_id=ctx.organization.id,
        celery_task_id=str(task_res.id),
        job_type="ai_research",
        target_type="account",
        target_id=account.id,
        status="queued",
        progress=0,
    )
    db.add(job)
    db.flush()
    record_activity_event(
        db,
        organization_id=ctx.organization.id,
        event_type="research_started",
        title="AI research started",
        description=f"Queued xAI Grok research for {account.name}.",
        status="running",
        actor_type="user",
        actor_id=ctx.user_profile.id if ctx.user_profile else None,
        account_id=account.id,
        job_id=job.id,
        metadata={"account_name": account.name},
    )
    db.commit()

    return ResearchTriggerResponse(
        job_id=str(job.id),
        account_id=str(account.id),
        status="queued",
    )


@router.get(
    "/accounts/{account_id}/history",
    response_model=list[ResearchHistoryItemResponse],
)
def list_account_research_history(
    account_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[ResearchHistoryItemResponse]:
    """List AI research runs for an account."""
    account = db.scalar(
        select(Account.id).where(
            Account.id == account_id,
            Account.organization_id == ctx.organization.id,
            Account.deleted_at.is_(None),
        )
    )
    if account is None:
        raise AppError(code="ACCOUNT_NOT_FOUND", message="Account not found.", status_code=404)

    rows = list(
        db.scalars(
            select(AiResearch)
            .where(
                AiResearch.organization_id == ctx.organization.id,
                AiResearch.account_id == account_id,
            )
            .order_by(desc(AiResearch.created_at))
        ).all()
    )
    return [
        ResearchHistoryItemResponse(
            id=str(r.id),
            account_id=str(r.account_id),
            model_name=r.model_name,
            prompt_version=r.prompt_version,
            status=r.status,
            error_message=r.error_message,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/accounts/{account_id}/status", response_model=ResearchStatusResponse)
def get_account_research_status(
    account_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ResearchStatusResponse:
    """Return latest research and background job status for an account."""
    account = db.scalar(
        select(Account.id).where(
            Account.id == account_id,
            Account.organization_id == ctx.organization.id,
            Account.deleted_at.is_(None),
        )
    )
    if account is None:
        raise AppError(code="ACCOUNT_NOT_FOUND", message="Account not found.", status_code=404)

    latest = db.scalar(
        select(AiResearch)
        .where(
            AiResearch.organization_id == ctx.organization.id,
            AiResearch.account_id == account_id,
        )
        .order_by(desc(AiResearch.created_at))
    )
    latest_job = db.scalar(
        select(BackgroundJob)
        .where(
            BackgroundJob.organization_id == ctx.organization.id,
            BackgroundJob.target_type == "account",
            BackgroundJob.target_id == account_id,
            BackgroundJob.job_type == "ai_research",
        )
        .order_by(desc(BackgroundJob.created_at))
    )

    return ResearchStatusResponse(
        account_id=str(account_id),
        latest_research_id=str(latest.id) if latest else None,
        research_status=latest.status if latest else "not_started",
        job_status=latest_job.status if latest_job else None,
        error_message=latest.error_message if latest else None,
        updated_at=latest.updated_at if latest else None,
    )


@router.get("/{research_id}", response_model=ResearchDetailResponse)
def get_research_detail(
    research_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ResearchDetailResponse:
    """Return structured Pydantic-validated research details and telemetry."""
    research = db.scalar(
        select(AiResearch).where(
            AiResearch.id == research_id,
            AiResearch.organization_id == ctx.organization.id,
        )
    )
    if research is None:
        raise AppError(
            code="RESEARCH_NOT_FOUND",
            message="Research report not found.",
            status_code=404,
        )

    account = db.scalar(select(Account).where(Account.id == research.account_id))
    raw = dict(research.raw_structured_json or {})
    telemetry = raw.pop("_telemetry", None)
    structured = (
        GrokCompanyResearchOutput.model_validate(raw)
        if research.status == "completed" and raw
        else None
    )

    return ResearchDetailResponse(
        id=str(research.id),
        account_id=str(research.account_id),
        account_name=account.name if account else "Unknown",
        model_name=research.model_name,
        prompt_version=research.prompt_version,
        status=research.status,
        error_message=research.error_message,
        structured_output=structured,
        token_usage=telemetry.get("token_usage") if telemetry else None,
        latency_ms=telemetry.get("latency_ms") if telemetry else None,
        created_at=research.created_at,
    )


@router.post("/{research_id}/retry", response_model=ResearchTriggerResponse)
def retry_failed_research(
    research_id: uuid.UUID,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.RESEARCH_RUN)),
    db: Session = Depends(get_db),
) -> ResearchTriggerResponse:
    """Retry a failed AI research report."""
    _ensure_xai_configured()

    research = db.scalar(
        select(AiResearch).where(
            AiResearch.id == research_id,
            AiResearch.organization_id == ctx.organization.id,
        )
    )
    if research is None:
        raise AppError(
            code="RESEARCH_NOT_FOUND",
            message="Research report not found.",
            status_code=404,
        )
    if research.status != "failed":
        raise AppError(
            code="RETRY_NOT_ALLOWED",
            message="Only failed research runs can be retried.",
            status_code=409,
        )

    task_res = run_company_research_task.delay(str(ctx.organization.id), str(research.account_id))
    job = BackgroundJob(
        organization_id=ctx.organization.id,
        celery_task_id=str(task_res.id),
        job_type="ai_research",
        target_type="account",
        target_id=research.account_id,
        status="queued",
        progress=0,
    )
    db.add(job)
    db.flush()
    record_activity_event(
        db,
        organization_id=ctx.organization.id,
        event_type="background_task_retried",
        title="Background task retried",
        description=f"Retried failed AI research for account {research.account_id}.",
        status="running",
        actor_type="user",
        actor_id=ctx.user_profile.id if ctx.user_profile else None,
        account_id=research.account_id,
        job_id=job.id,
        metadata={"research_id": str(research.id)},
    )
    db.commit()

    return ResearchTriggerResponse(
        job_id=str(job.id),
        account_id=str(research.account_id),
        status="queued",
    )
