"""Celery tasks for deterministic ICP lead scoring."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.database.models import Account
from app.database.session import SessionLocal
from app.modules.jobs.reliability import HardenedTask
from app.modules.scoring.service import evaluate_and_persist_account_score, resolve_profile_for_org
from app.workers.celery_app import celery_app


@celery_app.task(
    name="scoring.evaluate_account",
    base=HardenedTask,
    bind=True,
    autoretry_for=(OSError, ConnectionError),
    retry_backoff=True,
    retry_jitter=True,
    retry_backoff_max=300,
    max_retries=3,
)
def evaluate_account_score_task(
    self,
    organization_id: str,
    account_id: str,
    icp_profile_id: str | None = None,
) -> dict[str, str | int]:
    """Evaluate and persist an account's deterministic ICP score."""
    org_uuid = uuid.UUID(organization_id)
    acc_uuid = uuid.UUID(account_id)
    with SessionLocal() as db:
        account = db.scalar(
            select(Account).where(Account.id == acc_uuid, Account.organization_id == org_uuid)
        )
        if account is None:
            return {"account_id": account_id, "status": "not_found"}
        profile = resolve_profile_for_org(
            db, org_uuid, uuid.UUID(icp_profile_id) if icp_profile_id else None
        )
        if profile is None:
            return {"account_id": account_id, "status": "no_icp_profile"}
        score = evaluate_and_persist_account_score(
            db,
            organization_id=org_uuid,
            account=account,
            profile=profile,
        )
        return {
            "account_id": account_id,
            "score": score.score,
            "tier": score.tier,
            "status": "completed",
        }
