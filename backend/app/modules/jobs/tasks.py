"""Celery tasks for transactional outbox dispatch."""

from __future__ import annotations

from app.database.session import SessionLocal
from app.modules.jobs.outbox import dispatch_outbox_events_sync
from app.modules.jobs.reliability import HardenedTask
from app.workers.celery_app import celery_app


@celery_app.task(
    name="jobs.dispatch_outbox_events",
    base=HardenedTask,
    bind=True,
    autoretry_for=(OSError, ConnectionError),
    retry_backoff=True,
    retry_jitter=True,
    retry_backoff_max=120,
    max_retries=3,
)
def dispatch_outbox_events_task(self, limit: int = 50) -> dict[str, int]:
    """Periodic Celery Beat task publishing pending transactional outbox events."""
    with SessionLocal() as db:
        return dispatch_outbox_events_sync(db, limit=limit)
