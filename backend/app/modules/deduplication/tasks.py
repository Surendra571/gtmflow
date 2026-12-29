"""Celery tasks for account deduplication scanning."""

from __future__ import annotations

import uuid

from app.database.session import SessionLocal
from app.modules.deduplication.service import scan_account_duplicates
from app.modules.jobs.reliability import HardenedTask
from app.workers.celery_app import celery_app


@celery_app.task(
    name="deduplication.scan_account",
    base=HardenedTask,
    bind=True,
    autoretry_for=(OSError, ConnectionError),
    retry_backoff=True,
    retry_jitter=True,
    retry_backoff_max=300,
    max_retries=3,
)
def scan_account_duplicates_task(
    self, organization_id: str, account_id: str
) -> dict[str, str | int]:
    """Scan an account for exact and fuzzy duplicate candidates within the tenant."""
    with SessionLocal() as db:
        matches = scan_account_duplicates(
            db,
            organization_id=uuid.UUID(organization_id),
            account_id=uuid.UUID(account_id),
        )
        return {
            "account_id": account_id,
            "matches_found": len(matches),
            "status": "completed",
        }
