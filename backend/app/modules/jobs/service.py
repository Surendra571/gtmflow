"""Business logic for job history, retries, and worker health checks."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import redis
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import request_id_ctx
from app.database.models import ActivityEvent, AuditLog, BackgroundJob, OutboxEvent
from app.modules.jobs.reliability import RETRYABLE_JOB_STATUSES
from app.modules.jobs.schemas import BackgroundJobResponse, WorkerHealthResponse

JOB_TYPE_TO_TASK_NAME: dict[str, str] = {
    "csv_import": "ingestion.process_import_batch",
    "normalization": "normalization.normalize_account",
    "deduplication": "deduplication.scan_account",
    "enrichment": "enrichment.enrich_account",
    "icp_scoring": "scoring.evaluate_account",
    "ai_research": "research.run_company_research",
    "approval_notification": "approvals.send_approval_notification",
    "hubspot_sync": "crm.sync_account",
    "automation_workflow": "automation.execute_workflow",
}


def serialize_job(job: BackgroundJob) -> BackgroundJobResponse:
    meta = job.metadata_json or {}
    return BackgroundJobResponse(
        id=str(job.id),
        organization_id=str(job.organization_id),
        celery_task_id=job.celery_task_id,
        job_type=job.job_type,
        target_type=job.target_type,
        target_id=str(job.target_id) if job.target_id else None,
        status=job.status,
        progress=job.progress,
        error_message=job.error_message,
        correlation_id=meta.get("correlation_id"),
        idempotency_key=meta.get("idempotency_key"),
        attempt=int(meta.get("attempt", 0)),
        max_retries=int(meta.get("max_retries", 3)),
        dead_letter=bool(meta.get("dead_letter", False) or job.status == "dead_letter"),
        failure_type=meta.get("failure_type"),
        metadata_json=job.metadata_json,
        started_at=job.started_at,
        finished_at=job.finished_at,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


def list_jobs_for_org(
    db: Session,
    organization_id: uuid.UUID,
    *,
    status_filter: str | None = None,
    job_type_filter: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[BackgroundJob], int]:
    stmt = select(BackgroundJob).where(BackgroundJob.organization_id == organization_id)
    count_stmt = select(func.count(BackgroundJob.id)).where(
        BackgroundJob.organization_id == organization_id
    )

    if status_filter and status_filter != "all":
        stmt = stmt.where(BackgroundJob.status == status_filter)
        count_stmt = count_stmt.where(BackgroundJob.status == status_filter)
    if job_type_filter:
        stmt = stmt.where(BackgroundJob.job_type == job_type_filter)
        count_stmt = count_stmt.where(BackgroundJob.job_type == job_type_filter)

    total = int(db.scalar(count_stmt) or 0)
    rows = list(
        db.scalars(
            stmt.order_by(desc(BackgroundJob.created_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return rows, total


def get_job_for_org(
    db: Session,
    organization_id: uuid.UUID,
    job_id: uuid.UUID,
) -> BackgroundJob:
    job = db.scalar(
        select(BackgroundJob).where(
            BackgroundJob.id == job_id,
            BackgroundJob.organization_id == organization_id,
        )
    )
    if job is None:
        raise AppError(code="JOB_NOT_FOUND", message="Background job not found.", status_code=404)
    return job


def retry_failed_job_for_org(
    db: Session,
    *,
    organization_id: uuid.UUID,
    job_id: uuid.UUID,
    actor_user_id: uuid.UUID | None = None,
    dispatch_fn: Any = None,
) -> BackgroundJob:
    """Retry a failed or dead-lettered job safely with a fresh task ID and correlation ID."""
    job = get_job_for_org(db, organization_id, job_id)
    if job.status not in RETRYABLE_JOB_STATUSES:
        raise AppError(
            code="JOB_NOT_RETRYABLE",
            message=f"Job in status '{job.status}' cannot be retried.",
            status_code=409,
        )

    meta = dict(job.metadata_json or {})
    task_name = meta.get("task_name") or JOB_TYPE_TO_TASK_NAME.get(job.job_type)
    if not task_name:
        raise AppError(
            code="JOB_TASK_UNKNOWN",
            message=f"No Celery task mapping found for job type '{job.job_type}'.",
            status_code=422,
        )

    task_kwargs = dict(meta.get("task_kwargs") or {})
    if not task_kwargs and job.target_id:
        if job.job_type == "csv_import":
            task_kwargs = {"batch_id": str(job.target_id)}
        elif job.job_type == "automation_workflow":
            task_kwargs = {
                "organization_id": str(organization_id),
                "execution_id": str(job.target_id),
            }
        else:
            task_kwargs = {
                "organization_id": str(organization_id),
                "account_id": str(job.target_id),
            }

    corr_id = request_id_ctx.get() or f"retry_{uuid.uuid4().hex[:12]}"
    new_celery_task_id = str(uuid.uuid4())

    job.celery_task_id = new_celery_task_id
    job.status = "queued"
    job.progress = 0
    job.error_message = None
    job.started_at = None
    job.finished_at = None
    meta["correlation_id"] = corr_id
    meta["manual_retries"] = int(meta.get("manual_retries", 0)) + 1
    meta["dead_letter"] = False
    meta.pop("failure_type", None)
    job.metadata_json = meta

    db.add(
        AuditLog(
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            actor_type="user",
            action="job.manual_retry",
            resource_type="background_job",
            resource_id=job.id,
            metadata_json={
                "job_type": job.job_type,
                "new_celery_task_id": new_celery_task_id,
                "correlation_id": corr_id,
            },
        )
    )
    db.add(
        ActivityEvent(
            organization_id=organization_id,
            event_type="background_task_retried",
            title=f"Job retried: {job.job_type}",
            description=f"Manually re-queued job {job.id} (attempt #{meta['manual_retries']}).",
            job_id=job.id,
            actor_type="user",
            actor_id=actor_user_id,
            status="info",
            metadata_json={"correlation_id": corr_id},
        )
    )

    if dispatch_fn is None:
        from app.workers.celery_app import celery_app

        dispatch_fn = celery_app.send_task

    dispatch_fn(
        task_name,
        kwargs=task_kwargs,
        task_id=new_celery_task_id,
        headers={
            "correlation_id": corr_id,
            "organization_id": str(organization_id),
            "job_id": str(job.id),
        },
    )
    db.commit()
    db.refresh(job)
    return job


def check_worker_health(
    db: Session,
    organization_id: uuid.UUID | None = None,
) -> WorkerHealthResponse:
    """Check Redis broker connectivity, Celery worker ping, and DB job/outbox queue depths."""
    settings = get_settings()
    redis_reachable = False
    redis_error: str | None = None
    active_workers: list[str] = []

    try:
        r = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=0.5, socket_timeout=0.5)
        redis_reachable = bool(r.ping())
    except Exception as exc:
        redis_error = str(exc)

    if redis_reachable:
        try:
            from app.workers.celery_app import celery_app

            ping_res = celery_app.control.inspect(timeout=0.5).ping() or {}
            active_workers = sorted(ping_res.keys())
        except Exception:
            active_workers = []

    statuses = ["queued", "running", "retrying", "completed", "failed", "dead_letter"]
    queue_counts: dict[str, int] = {s: 0 for s in statuses}
    stmt = select(BackgroundJob.status, func.count(BackgroundJob.id))
    if organization_id is not None:
        stmt = stmt.where(BackgroundJob.organization_id == organization_id)
    for st, cnt in db.execute(stmt.group_by(BackgroundJob.status)).all():
        queue_counts[str(st)] = int(cnt)

    outbox_pending_stmt = select(func.count(OutboxEvent.id)).where(
        OutboxEvent.status.in_(("pending", "retrying"))
    )
    outbox_dl_stmt = select(func.count(OutboxEvent.id)).where(OutboxEvent.status == "dead_letter")
    if organization_id is not None:
        outbox_pending_stmt = outbox_pending_stmt.where(
            OutboxEvent.organization_id == organization_id
        )
        outbox_dl_stmt = outbox_dl_stmt.where(OutboxEvent.organization_id == organization_id)

    outbox_pending = int(db.scalar(outbox_pending_stmt) or 0)
    outbox_dead_letter = int(db.scalar(outbox_dl_stmt) or 0)

    overall_status = "healthy" if redis_reachable and len(active_workers) > 0 else "degraded"
    return WorkerHealthResponse(
        status=overall_status,
        redis_reachable=redis_reachable,
        redis_error=redis_error,
        active_workers=active_workers,
        worker_count=len(active_workers),
        queue_counts=queue_counts,
        outbox_pending=outbox_pending,
        outbox_dead_letter=outbox_dead_letter,
        checked_at=datetime.now(UTC),
    )
