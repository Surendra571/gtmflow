import logging
from typing import Any

from celery import Celery
from celery.signals import worker_process_init, worker_shutting_down
from kombu import Queue

from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()
logger = logging.getLogger(__name__)

celery_app = Celery(
    "gtmflow",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.modules.ingestion.tasks",
        "app.modules.normalization.tasks",
        "app.modules.deduplication.tasks",
        "app.modules.enrichment.tasks",
        "app.modules.scoring.tasks",
        "app.modules.research.tasks",
        "app.modules.approvals.tasks",
        "app.modules.crm.tasks",
        "app.modules.automation.tasks",
        "app.modules.jobs.tasks",
        "app.modules.webhooks.tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_soft_time_limit=120,
    task_time_limit=180,
    task_default_retry_delay=5,
    task_publish_retry=True,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 3600},
    worker_hijack_root_logger=False,
    task_default_queue="default",
    task_queues=(
        Queue("default"),
        Queue("high_priority"),
        Queue("dead_letter"),
    ),
    task_routes={
        "crm.sync_account": {"queue": "high_priority"},
        "approvals.send_approval_notification": {"queue": "high_priority"},
        "jobs.dispatch_outbox_events": {"queue": "high_priority"},
    },
    beat_schedule={
        "dispatch-outbox-every-30s": {
            "task": "jobs.dispatch_outbox_events",
            "schedule": 30.0,
        },
        "run-scheduled-automations-every-5m": {
            "task": "automation.run_scheduled_workflows",
            "schedule": 300.0,
        },
    },
)


@worker_process_init.connect
def on_worker_process_init(**_kwargs: Any) -> None:
    """Configure structured JSON logging in every Celery worker process."""
    configure_logging(settings.log_level)
    logger.info("Celery worker process initialized")


@worker_shutting_down.connect
def on_worker_shutting_down(
    sig: Any = None, how: Any = None, exitcode: Any = None, **_kwargs: Any
) -> None:
    """Log graceful worker shutdown so in-flight late-acked tasks are observable."""
    logger.info(
        "Celery worker shutting down gracefully",
        extra={"signal": str(sig), "how": str(how), "exitcode": exitcode},
    )
