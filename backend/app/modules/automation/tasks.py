"""Celery tasks for sequential and scheduled automation workflows."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.database.models import AutomationExecution, AutomationWorkflow
from app.database.session import SessionLocal
from app.modules.automation.service import AutomationTransientError, execute_workflow_sync
from app.modules.jobs.reliability import HardenedTask, enqueue_job
from app.workers.celery_app import celery_app


@celery_app.task(
    name="automation.execute_workflow",
    base=HardenedTask,
    bind=True,
    autoretry_for=(AutomationTransientError, OSError, ConnectionError),
    retry_backoff=True,
    retry_jitter=True,
    retry_backoff_max=300,
    max_retries=3,
)
def execute_workflow_task(
    self,
    organization_id: str,
    execution_id: str,
) -> dict[str, str]:
    """Celery task executing a sequential automation workflow."""
    with SessionLocal() as db:
        execution = execute_workflow_sync(
            db,
            organization_id=uuid.UUID(organization_id),
            execution_id=uuid.UUID(execution_id),
        )
        return {
            "execution_id": str(execution.id),
            "status": execution.status,
        }


@celery_app.task(
    name="automation.run_scheduled_workflows",
    base=HardenedTask,
    bind=True,
    autoretry_for=(OSError, ConnectionError),
    retry_backoff=True,
    retry_jitter=True,
    retry_backoff_max=300,
    max_retries=3,
)
def run_scheduled_workflows_task(self) -> dict[str, int]:
    """Periodic Celery Beat task queueing active scheduled_execution workflows."""
    queued_count = 0
    with SessionLocal() as db:
        workflows = list(
            db.scalars(
                select(AutomationWorkflow).where(
                    AutomationWorkflow.trigger_type == "scheduled_execution",
                    AutomationWorkflow.is_active.is_(True),
                    AutomationWorkflow.deleted_at.is_(None),
                )
            ).all()
        )
        for wf in workflows:
            execution = AutomationExecution(
                organization_id=wf.organization_id,
                workflow_id=wf.id,
                status="queued",
                step_results_json=[],
            )
            db.add(execution)
            db.flush()
            enqueue_job(
                db,
                organization_id=wf.organization_id,
                job_type="automation_workflow",
                task_name="automation.execute_workflow",
                task_kwargs={
                    "organization_id": str(wf.organization_id),
                    "execution_id": str(execution.id),
                },
                target_type="automation_execution",
                target_id=execution.id,
                idempotency_key=f"sched:{wf.id}:{execution.id}",
            )
            queued_count += 1
    return {"scheduled_workflows_queued": queued_count}
