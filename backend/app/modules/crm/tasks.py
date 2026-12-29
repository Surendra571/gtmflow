import uuid

from app.database.session import SessionLocal
from app.integrations.hubspot.client import HubSpotTransientError
from app.modules.crm.service import sync_approved_account_sync
from app.modules.jobs.reliability import HardenedTask
from app.workers.celery_app import celery_app


@celery_app.task(
    name="crm.sync_account",
    base=HardenedTask,
    bind=True,
    autoretry_for=(HubSpotTransientError, OSError, ConnectionError),
    retry_backoff=True,
    retry_jitter=True,
    retry_backoff_max=300,
    max_retries=4,
)
def sync_account_to_hubspot_task(
    self,
    organization_id: str,
    account_id: str,
) -> dict[str, str]:
    """Celery task syncing an approved account to HubSpot (never retries permanent 4xx errors)."""
    attempt = int(getattr(self.request, "retries", 0)) + 1
    with SessionLocal() as db:
        log = sync_approved_account_sync(
            db,
            organization_id=uuid.UUID(organization_id),
            account_id=uuid.UUID(account_id),
            attempt_number=attempt,
        )
        return {
            "sync_log_id": str(log.id),
            "account_id": account_id,
            "status": log.status,
        }
