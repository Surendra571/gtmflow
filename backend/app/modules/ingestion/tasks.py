import uuid

from app.database.session import SessionLocal
from app.modules.ingestion.service import process_import_batch_sync
from app.modules.jobs.reliability import HardenedTask
from app.workers.celery_app import celery_app


@celery_app.task(
    name="ingestion.process_import_batch",
    base=HardenedTask,
    bind=True,
    autoretry_for=(OSError, ConnectionError),
    retry_backoff=True,
    retry_jitter=True,
    retry_backoff_max=300,
    max_retries=3,
)
def process_import_batch_task(self, batch_id: str) -> dict[str, str | int]:
    """Celery task processing an uploaded CSV import batch."""
    with SessionLocal() as db:
        batch = process_import_batch_sync(db, uuid.UUID(batch_id))
        return {
            "batch_id": str(batch.id),
            "status": batch.status,
            "valid_rows": batch.valid_rows,
            "duplicate_rows": batch.duplicate_rows,
            "error_rows": batch.error_rows,
        }
