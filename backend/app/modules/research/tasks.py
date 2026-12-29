import uuid

from app.database.session import SessionLocal
from app.integrations.xai.client import XaiTransientError
from app.modules.jobs.reliability import HardenedTask
from app.modules.research.service import run_company_research_sync
from app.workers.celery_app import celery_app


@celery_app.task(
    name="research.run_company_research",
    base=HardenedTask,
    bind=True,
    autoretry_for=(XaiTransientError, OSError, ConnectionError),
    retry_backoff=True,
    retry_jitter=True,
    retry_backoff_max=300,
    max_retries=3,
)
def run_company_research_task(
    self,
    organization_id: str,
    account_id: str,
) -> dict[str, str]:
    """Celery task executing xAI Grok company research."""
    with SessionLocal() as db:
        research = run_company_research_sync(
            db,
            organization_id=uuid.UUID(organization_id),
            account_id=uuid.UUID(account_id),
        )
        return {
            "research_id": str(research.id),
            "account_id": account_id,
            "status": research.status,
            "model_name": research.model_name,
        }
