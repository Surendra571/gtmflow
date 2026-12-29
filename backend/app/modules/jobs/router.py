"""FastAPI router for background jobs, outbox inspection, retries, and worker health."""

from __future__ import annotations

import math
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.database.models import OutboxEvent
from app.database.session import get_db
from app.modules.auth.context import AuthContext
from app.modules.auth.dependencies import (
    get_auth_context,
    require_permission,
    require_writable_org,
)
from app.modules.auth.permissions import Permission
from app.modules.jobs.schemas import (
    BackgroundJobListResponse,
    BackgroundJobResponse,
    BackgroundJobStatusResponse,
    OutboxEventResponse,
    WorkerHealthResponse,
)
from app.modules.jobs.service import (
    check_worker_health,
    get_job_for_org,
    list_jobs_for_org,
    retry_failed_job_for_org,
    serialize_job,
)

router = APIRouter(tags=["jobs"])


@router.get("/jobs", response_model=BackgroundJobListResponse)
def list_background_jobs(
    status: str | None = Query(default=None),
    job_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> BackgroundJobListResponse:
    """List background job history for the authenticated organization."""
    rows, total = list_jobs_for_org(
        db,
        ctx.organization.id,
        status_filter=status,
        job_type_filter=job_type,
        page=page,
        page_size=page_size,
    )
    return BackgroundJobListResponse(
        items=[serialize_job(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/jobs/outbox", response_model=list[OutboxEventResponse])
def list_outbox_events(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[OutboxEventResponse]:
    """List recent transactional outbox events for the authenticated organization."""
    rows = list(
        db.scalars(
            select(OutboxEvent)
            .where(OutboxEvent.organization_id == ctx.organization.id)
            .order_by(desc(OutboxEvent.created_at))
            .limit(50)
        ).all()
    )
    return [
        OutboxEventResponse(
            id=str(r.id),
            event_type=r.event_type,
            aggregate_type=r.aggregate_type,
            aggregate_id=str(r.aggregate_id),
            status=r.status,
            retry_count=r.retry_count,
            payload_json=r.payload_json,
            published_at=r.published_at,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/jobs/{job_id}", response_model=BackgroundJobResponse)
def get_background_job_details(
    job_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> BackgroundJobResponse:
    """Return full details and failure reasons for a background job."""
    job = get_job_for_org(db, ctx.organization.id, job_id)
    return serialize_job(job)


@router.get("/jobs/{job_id}/status", response_model=BackgroundJobStatusResponse)
def get_background_job_status(
    job_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> BackgroundJobStatusResponse:
    """Lightweight status endpoint for polling a background job."""
    job = get_job_for_org(db, ctx.organization.id, job_id)
    meta = job.metadata_json or {}
    return BackgroundJobStatusResponse(
        id=str(job.id),
        celery_task_id=job.celery_task_id,
        status=job.status,
        progress=job.progress,
        error_message=job.error_message,
        dead_letter=bool(meta.get("dead_letter", False) or job.status == "dead_letter"),
        attempt=int(meta.get("attempt", 0)),
        max_retries=int(meta.get("max_retries", 3)),
        correlation_id=meta.get("correlation_id"),
    )


@router.post("/jobs/{job_id}/retry", response_model=BackgroundJobResponse)
def retry_background_job(
    job_id: uuid.UUID,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ACCOUNTS_ENRICH)),
    db: Session = Depends(get_db),
) -> BackgroundJobResponse:
    """Retry a failed or dead-lettered background job."""
    job = retry_failed_job_for_org(
        db,
        organization_id=ctx.organization.id,
        job_id=job_id,
        actor_user_id=ctx.user_profile.id if ctx.user_profile else None,
    )
    return serialize_job(job)


@router.get("/workers/health", response_model=WorkerHealthResponse)
def get_workers_health(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> WorkerHealthResponse:
    """Return Redis broker connectivity, Celery worker ping, and tenant queue counts."""
    return check_worker_health(db, organization_id=ctx.organization.id)
