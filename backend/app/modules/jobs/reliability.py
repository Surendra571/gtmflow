"""Reliability primitives for Celery tasks: idempotency, retries, and dead-lettering."""

from __future__ import annotations

import logging
import random
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from celery import Task
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.logging import organization_id_ctx, request_id_ctx
from app.database.models import ActivityEvent, AuditLog, BackgroundJob, OutboxEvent
from app.database.session import SessionLocal

logger = logging.getLogger(__name__)

ACTIVE_JOB_STATUSES = ("queued", "running", "retrying")
RETRYABLE_JOB_STATUSES = ("failed", "dead_letter")


def calculate_backoff_with_jitter(
    attempt: int,
    *,
    base_seconds: int = 2,
    max_seconds: int = 300,
) -> float:
    """Compute bounded exponential backoff with full jitter."""
    ceiling = min(max_seconds, base_seconds * (2 ** max(0, attempt - 1)))
    jitter = random.uniform(0.0, max(1.0, ceiling * 0.25))  # noqa: S311
    return round(min(float(max_seconds), float(ceiling) + jitter), 3)


def find_active_job_by_idempotency_key(
    db: Session,
    organization_id: uuid.UUID,
    job_type: str,
    idempotency_key: str,
) -> BackgroundJob | None:
    """Return an existing active job matching the given idempotency key to prevent duplicates."""
    candidates = db.scalars(
        select(BackgroundJob)
        .where(
            BackgroundJob.organization_id == organization_id,
            BackgroundJob.job_type == job_type,
            BackgroundJob.status.in_(ACTIVE_JOB_STATUSES),
        )
        .order_by(desc(BackgroundJob.created_at))
        .limit(50)
    ).all()
    for job in candidates:
        meta = job.metadata_json or {}
        if meta.get("idempotency_key") == idempotency_key:
            return job
    return None


def enqueue_job(
    db: Session,
    *,
    organization_id: uuid.UUID,
    job_type: str,
    task_name: str,
    task_kwargs: dict[str, Any],
    target_type: str | None = None,
    target_id: uuid.UUID | None = None,
    idempotency_key: str | None = None,
    correlation_id: str | None = None,
    max_retries: int = 3,
    dispatch_fn: Callable[..., Any] | None = None,
) -> tuple[BackgroundJob, bool]:
    """Persist a BackgroundJob and dispatch its Celery task with duplicate protection.

    Returns (job, created) where created=False means an active duplicate was deduplicated.
    """
    if idempotency_key:
        existing = find_active_job_by_idempotency_key(
            db, organization_id, job_type, idempotency_key
        )
        if existing is not None:
            logger.info(
                "Duplicate task prevented by idempotency key",
                extra={
                    "job_id": str(existing.id),
                    "job_type": job_type,
                    "idempotency_key": idempotency_key,
                },
            )
            return existing, False

    corr_id = correlation_id or request_id_ctx.get() or f"corr_{uuid.uuid4().hex[:12]}"
    celery_task_id = str(uuid.uuid4())

    job = BackgroundJob(
        organization_id=organization_id,
        celery_task_id=celery_task_id,
        job_type=job_type,
        target_type=target_type,
        target_id=target_id,
        status="queued",
        progress=0,
        metadata_json={
            "idempotency_key": idempotency_key,
            "correlation_id": corr_id,
            "task_name": task_name,
            "task_kwargs": task_kwargs,
            "attempt": 0,
            "max_retries": max_retries,
            "manual_retries": 0,
            "dead_letter": False,
        },
    )
    db.add(job)
    db.flush()

    if dispatch_fn is None:
        from app.workers.celery_app import celery_app

        dispatch_fn = celery_app.send_task

    dispatch_fn(
        task_name,
        kwargs=task_kwargs,
        task_id=celery_task_id,
        headers={
            "correlation_id": corr_id,
            "organization_id": str(organization_id),
            "job_id": str(job.id),
        },
    )
    db.commit()
    db.refresh(job)
    return job, True


def _update_job_meta(job: BackgroundJob, patch: dict[str, Any]) -> None:
    meta = dict(job.metadata_json or {})
    meta.update(patch)
    job.metadata_json = meta


def mark_job_running(
    db: Session,
    celery_task_id: str,
    *,
    attempt: int = 1,
    correlation_id: str | None = None,
) -> BackgroundJob | None:
    job = db.scalar(select(BackgroundJob).where(BackgroundJob.celery_task_id == celery_task_id))
    if job is None:
        return None
    job.status = "running"
    job.started_at = job.started_at or datetime.now(UTC)
    if job.progress < 10:
        job.progress = 10
    patch: dict[str, Any] = {"attempt": attempt}
    if correlation_id:
        patch["correlation_id"] = correlation_id
    _update_job_meta(job, patch)
    db.commit()
    return job


def mark_job_retrying(
    db: Session,
    celery_task_id: str,
    *,
    error_message: str,
    attempt: int,
    max_retries: int,
    next_retry_delay: float | None = None,
) -> BackgroundJob | None:
    job = db.scalar(select(BackgroundJob).where(BackgroundJob.celery_task_id == celery_task_id))
    if job is None:
        return None
    job.status = "retrying"
    job.error_message = error_message[:2000]
    _update_job_meta(
        job,
        {
            "attempt": attempt,
            "max_retries": max_retries,
            "last_retry_at": datetime.now(UTC).isoformat(),
            "next_retry_delay_seconds": next_retry_delay,
        },
    )
    db.commit()
    return job


def mark_job_completed(
    db: Session,
    celery_task_id: str,
    *,
    result: Any = None,
) -> BackgroundJob | None:
    job = db.scalar(select(BackgroundJob).where(BackgroundJob.celery_task_id == celery_task_id))
    if job is None:
        return None
    job.status = "completed"
    job.progress = 100
    job.error_message = None
    job.finished_at = datetime.now(UTC)
    if isinstance(result, dict):
        _update_job_meta(job, {"result": result})
    db.commit()
    return job


def mark_job_dead_letter(
    db: Session,
    celery_task_id: str,
    *,
    error_message: str,
    failure_type: str = "exhausted_retries",
    attempt: int = 1,
    max_retries: int = 3,
) -> BackgroundJob | None:
    """Move a permanently failed or retry-exhausted job into dead-letter status."""
    job = db.scalar(select(BackgroundJob).where(BackgroundJob.celery_task_id == celery_task_id))
    if job is None:
        return None

    now = datetime.now(UTC)
    job.status = "dead_letter"
    job.error_message = error_message[:2000]
    job.finished_at = now
    _update_job_meta(
        job,
        {
            "dead_letter": True,
            "dead_lettered_at": now.isoformat(),
            "failure_type": failure_type,
            "attempt": attempt,
            "max_retries": max_retries,
        },
    )

    corr_id = (job.metadata_json or {}).get("correlation_id")
    db.add(
        AuditLog(
            organization_id=job.organization_id,
            actor_type="worker",
            action="job.dead_lettered",
            resource_type="background_job",
            resource_id=job.id,
            metadata_json={
                "job_type": job.job_type,
                "failure_type": failure_type,
                "error_message": error_message[:500],
                "correlation_id": corr_id,
            },
        )
    )
    db.add(
        ActivityEvent(
            organization_id=job.organization_id,
            event_type="background_task_retried",
            title=f"Job dead-lettered: {job.job_type}",
            description=(
                f"Task {job.celery_task_id} failed permanently "
                f"({failure_type}): {error_message[:300]}"
            ),
            job_id=job.id,
            actor_type="worker",
            status="failed",
            metadata_json={"failure_type": failure_type, "correlation_id": corr_id},
        )
    )
    db.add(
        OutboxEvent(
            organization_id=job.organization_id,
            event_type="job.dead_lettered",
            aggregate_type="background_job",
            aggregate_id=job.id,
            payload_json={
                "job_id": str(job.id),
                "job_type": job.job_type,
                "failure_type": failure_type,
                "error_message": error_message[:500],
                "correlation_id": corr_id,
            },
            status="pending",
        )
    )
    db.commit()
    return job


class HardenedTask(Task):
    """Celery Task base class providing correlation context, status tracking, and dead-lettering."""

    abstract = True
    soft_time_limit = 120
    time_limit = 180

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        headers = getattr(self.request, "headers", None) or {}
        corr_id = headers.get("correlation_id") or getattr(self.request, "id", None)
        org_id = headers.get("organization_id") or kwargs.get("organization_id")
        req_token = request_id_ctx.set(str(corr_id) if corr_id else None)
        org_token = organization_id_ctx.set(str(org_id) if org_id else None)
        try:
            task_id = getattr(self.request, "id", None)
            if task_id:
                attempt = int(getattr(self.request, "retries", 0)) + 1
                with SessionLocal() as db:
                    mark_job_running(
                        db,
                        str(task_id),
                        attempt=attempt,
                        correlation_id=str(corr_id) if corr_id else None,
                    )
            return super().__call__(*args, **kwargs)
        finally:
            request_id_ctx.reset(req_token)
            organization_id_ctx.reset(org_token)

    def on_retry(self, exc: Exception, task_id: str, args: Any, kwargs: Any, einfo: Any) -> None:
        attempt = int(getattr(self.request, "retries", 0)) + 1
        max_retries = int(getattr(self, "max_retries", 3) or 3)
        delay = calculate_backoff_with_jitter(attempt)
        logger.warning(
            "Task scheduled for retry",
            extra={
                "task_name": self.name,
                "task_id": task_id,
                "attempt": attempt,
                "max_retries": max_retries,
                "error": str(exc),
            },
        )
        with SessionLocal() as db:
            mark_job_retrying(
                db,
                str(task_id),
                error_message=str(exc),
                attempt=attempt,
                max_retries=max_retries,
                next_retry_delay=delay,
            )

    def on_failure(self, exc: Exception, task_id: str, args: Any, kwargs: Any, einfo: Any) -> None:
        retries = int(getattr(self.request, "retries", 0))
        max_retries = int(getattr(self, "max_retries", 3) or 3)
        failure_type = "exhausted_retries" if retries >= max_retries else "permanent_error"
        logger.error(
            "Task moved to dead-letter state",
            extra={
                "task_name": self.name,
                "task_id": task_id,
                "failure_type": failure_type,
                "error": str(exc),
            },
        )
        with SessionLocal() as db:
            mark_job_dead_letter(
                db,
                str(task_id),
                error_message=str(exc),
                failure_type=failure_type,
                attempt=retries + 1,
                max_retries=max_retries,
            )

    def on_success(self, retval: Any, task_id: str, args: Any, kwargs: Any) -> None:
        with SessionLocal() as db:
            mark_job_completed(db, str(task_id), result=retval)
