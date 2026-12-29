"""Celery task for asynchronous webhook event processing."""

from __future__ import annotations

import uuid

from app.database.session import SessionLocal
from app.modules.jobs.reliability import HardenedTask
from app.modules.webhooks.service import WebhookTransientError, process_webhook_event_sync
from app.workers.celery_app import celery_app


@celery_app.task(
    name="webhooks.process_webhook_event",
    base=HardenedTask,
    bind=True,
    autoretry_for=(WebhookTransientError, OSError, ConnectionError),
    retry_backoff=True,
    retry_jitter=True,
    retry_backoff_max=300,
    max_retries=4,
)
def process_webhook_event_task(self, webhook_event_id: str) -> dict[str, str]:
    """Process a verified, deduplicated webhook event asynchronously."""
    with SessionLocal() as db:
        ev = process_webhook_event_sync(db, uuid.UUID(webhook_event_id))
        return {
            "webhook_event_id": str(ev.id),
            "provider": ev.provider,
            "status": ev.status,
        }
