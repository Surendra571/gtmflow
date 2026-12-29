"""Celery tasks for account and contact normalization."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.database.models import Account
from app.database.session import SessionLocal
from app.modules.jobs.reliability import HardenedTask
from app.modules.normalization.utils import (
    normalize_company_name,
    normalize_country,
    normalize_domain,
    normalize_employee_range,
    normalize_industry,
)
from app.workers.celery_app import celery_app


@celery_app.task(
    name="normalization.normalize_account",
    base=HardenedTask,
    bind=True,
    autoretry_for=(OSError, ConnectionError),
    retry_backoff=True,
    retry_jitter=True,
    retry_backoff_max=300,
    max_retries=3,
)
def normalize_account_task(self, organization_id: str, account_id: str) -> dict[str, str]:
    """Normalize an account's name, domain, country, industry, and employee range."""
    org_uuid = uuid.UUID(organization_id)
    acc_uuid = uuid.UUID(account_id)
    with SessionLocal() as db:
        account = db.scalar(
            select(Account).where(
                Account.id == acc_uuid,
                Account.organization_id == org_uuid,
                Account.deleted_at.is_(None),
            )
        )
        if account is None:
            return {"account_id": account_id, "status": "not_found"}

        account.normalized_name = normalize_company_name(account.name)
        if account.domain:
            account.normalized_domain = normalize_domain(account.domain)
        if account.country:
            account.country = normalize_country(account.country)
        if account.industry:
            account.industry = normalize_industry(account.industry)
        if account.employee_range:
            account.employee_range = normalize_employee_range(account.employee_range)
        db.commit()
        return {"account_id": account_id, "status": "normalized"}
