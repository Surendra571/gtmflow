import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.database.models import Account, AuditLog, BackgroundJob, EnrichmentHistory
from app.database.session import get_db
from app.modules.audit.activity import record_activity_event
from app.modules.auth.context import AuthContext
from app.modules.auth.dependencies import (
    get_auth_context,
    require_permission,
    require_writable_org,
)
from app.modules.auth.permissions import Permission
from app.modules.enrichment.schemas import (
    ActivityTimelineItemResponse,
    EnrichmentHistoryItemResponse,
    EnrichTriggerResponse,
)
from app.modules.enrichment.tasks import enrich_account_task

router = APIRouter(prefix="/enrichment", tags=["enrichment"])


@router.post(
    "/accounts/{account_id}",
    response_model=EnrichTriggerResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def trigger_account_enrichment(
    account_id: uuid.UUID,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ACCOUNTS_ENRICH)),
    db: Session = Depends(get_db),
) -> EnrichTriggerResponse:
    """Enqueue background enrichment for an organization account."""
    account = db.scalar(
        select(Account).where(
            Account.id == account_id,
            Account.organization_id == ctx.organization.id,
            Account.deleted_at.is_(None),
        )
    )
    if account is None:
        raise AppError(code="ACCOUNT_NOT_FOUND", message="Account not found.", status_code=404)

    task_res = enrich_account_task.delay(str(ctx.organization.id), str(account.id))
    job = BackgroundJob(
        organization_id=ctx.organization.id,
        celery_task_id=str(task_res.id),
        job_type="enrich",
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
        event_type="enrichment_started",
        title="Enrichment started",
        description=f"Queued firmographic enrichment for {account.name}.",
        status="running",
        actor_type="user",
        actor_id=ctx.user_profile.id if ctx.user_profile else None,
        account_id=account.id,
        job_id=job.id,
        metadata={"account_name": account.name},
    )
    db.commit()

    return EnrichTriggerResponse(
        job_id=str(job.id),
        account_id=str(account.id),
        status="queued",
    )


@router.get(
    "/accounts/{account_id}/history",
    response_model=list[EnrichmentHistoryItemResponse],
)
def get_account_enrichment_history(
    account_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[EnrichmentHistoryItemResponse]:
    """Return enrichment provenance history for an organization account."""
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
            select(EnrichmentHistory)
            .where(
                EnrichmentHistory.organization_id == ctx.organization.id,
                EnrichmentHistory.account_id == account_id,
            )
            .order_by(desc(EnrichmentHistory.created_at))
        ).all()
    )
    return [
        EnrichmentHistoryItemResponse(
            id=str(r.id),
            account_id=str(r.account_id),
            provider=r.provider,
            status=r.status,
            enriched_fields_json=r.enriched_fields_json,
            error_message=r.error_message,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/activity", response_model=list[ActivityTimelineItemResponse])
def list_enrichment_activity(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[ActivityTimelineItemResponse]:
    """Return recent tenant-scoped activity timeline events."""
    rows = list(
        db.scalars(
            select(AuditLog)
            .where(AuditLog.organization_id == ctx.organization.id)
            .order_by(desc(AuditLog.created_at))
            .limit(50)
        ).all()
    )
    return [
        ActivityTimelineItemResponse(
            id=str(r.id),
            action=r.action,
            resource_type=r.resource_type,
            resource_id=str(r.resource_id) if r.resource_id else None,
            actor_type=r.actor_type,
            metadata_json=r.metadata_json,
            created_at=r.created_at,
        )
        for r in rows
    ]
