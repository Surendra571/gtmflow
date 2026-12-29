import uuid

from app.database.session import SessionLocal
from app.modules.enrichment.provider import EnrichmentTransientError
from app.modules.enrichment.service import enrich_account_sync
from app.modules.jobs.reliability import HardenedTask
from app.workers.celery_app import celery_app


@celery_app.task(
    name="enrichment.enrich_account",
    base=HardenedTask,
    bind=True,
    autoretry_for=(EnrichmentTransientError, OSError, ConnectionError),
    retry_backoff=True,
    retry_jitter=True,
    retry_backoff_max=300,
    max_retries=3,
)
def enrich_account_task(
    self,
    organization_id: str,
    account_id: str,
) -> dict[str, str]:
    """Celery task enriching an account via the configured EnrichmentProvider."""
    with SessionLocal() as db:
        history = enrich_account_sync(
            db,
            organization_id=uuid.UUID(organization_id),
            account_id=uuid.UUID(account_id),
        )
        return {
            "enrichment_id": str(history.id),
            "account_id": account_id,
            "status": history.status,
            "provider": history.provider,
        }
