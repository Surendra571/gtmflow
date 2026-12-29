import time
import uuid
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.database.models import (
    Account,
    AccountContact,
    AuditLog,
    BackgroundJob,
    Contact,
    EnrichmentHistory,
)
from app.modules.audit.activity import record_activity_event
from app.modules.enrichment.provider import (
    DevMockEnrichmentProvider,
    EnrichmentProvider,
    EnrichmentTransientError,
)
from app.modules.normalization.utils import (
    infer_department_and_seniority,
    normalize_employee_range,
    normalize_industry,
    normalize_job_title,
)


class ProviderRateLimiter:
    """Sliding-window in-process rate limiter per enrichment provider."""

    def __init__(self, max_per_minute: int = 30) -> None:
        self.max_per_minute = max_per_minute
        self._calls: dict[str, deque[float]] = defaultdict(deque)

    def check_and_record(self, provider_name: str) -> None:
        now = time.monotonic()
        window_start = now - 60.0
        q = self._calls[provider_name]
        while q and q[0] < window_start:
            q.popleft()
        if len(q) >= self.max_per_minute:
            raise EnrichmentTransientError(
                f"Rate limit exceeded for enrichment provider '{provider_name}'."
            )
        q.append(now)


_default_rate_limiter = ProviderRateLimiter(max_per_minute=60)


def enrich_account_sync(
    db: Session,
    organization_id: uuid.UUID,
    account_id: uuid.UUID,
    provider: EnrichmentProvider | None = None,
    rate_limiter: ProviderRateLimiter | None = None,
    cache_ttl_hours: int = 24,
) -> EnrichmentHistory:
    """Enrich an account & its linked contacts using a pluggable provider.

    - Checks cache (recent completed EnrichmentHistory within TTL).
    - Enforces rate limits.
    - Preserves original imported data before filling missing fields.
    - Stores provenance (verified vs inferred vs unavailable), confidence, source URL, timestamp.
    """
    active_provider = provider or DevMockEnrichmentProvider()
    limiter = rate_limiter or _default_rate_limiter

    account = db.scalar(
        select(Account).where(
            Account.id == account_id,
            Account.organization_id == organization_id,
            Account.deleted_at.is_(None),
        )
    )
    if account is None:
        raise ValueError(f"Account {account_id} not found for organization {organization_id}.")

    job = db.scalar(
        select(BackgroundJob).where(
            BackgroundJob.organization_id == organization_id,
            BackgroundJob.target_type == "account",
            BackgroundJob.target_id == account.id,
            BackgroundJob.job_type == "enrich",
            BackgroundJob.status.in_(["queued", "running"]),
        )
    )

    # Check cache within TTL
    cutoff = datetime.now(UTC) - timedelta(hours=cache_ttl_hours)
    cached = db.scalar(
        select(EnrichmentHistory)
        .where(
            EnrichmentHistory.organization_id == organization_id,
            EnrichmentHistory.account_id == account.id,
            EnrichmentHistory.provider == active_provider.name,
            EnrichmentHistory.status == "completed",
            EnrichmentHistory.created_at >= cutoff,
        )
        .order_by(desc(EnrichmentHistory.created_at))
    )
    if cached is not None:
        if job:
            job.status = "completed"
            job.progress = 100
            job.finished_at = datetime.now(UTC)
            db.commit()
        return cached

    account.enrichment_status = "running"
    if job:
        job.status = "running"
        job.started_at = datetime.now(UTC)
    db.commit()

    try:
        limiter.check_and_record(active_provider.name)
        result = active_provider.enrich_company(
            name=account.name,
            domain=account.normalized_domain or account.domain,
            website_url=account.website_url,
        )

        # Preserve original imported values before applying enrichment
        meta = dict(account.metadata_json or {})
        if "original_imported" not in meta:
            meta["original_imported"] = {
                "description": account.description,
                "industry": account.industry,
                "employee_count": account.employee_count,
                "website_url": account.website_url,
                "hq_country": account.hq_country,
                "hq_city": account.hq_city,
            }

        # Apply enriched fields only when missing (preserve original imported values)
        if not account.description and isinstance(result.description.value, str):
            account.description = result.description.value
        if not account.industry and isinstance(result.industry.value, str):
            account.industry = normalize_industry(result.industry.value)
        if account.employee_count is None and isinstance(result.employee_count.value, int):
            account.employee_count = result.employee_count.value
            account.employee_range = normalize_employee_range(employee_count=account.employee_count)
        if not account.website_url and isinstance(result.website.value, str):
            account.website_url = result.website.value
        if not account.hq_city and isinstance(result.headquarters.value, str):
            parts = [p.strip() for p in result.headquarters.value.split(",")]
            if len(parts) >= 2:
                account.hq_city = parts[0]
                if not account.hq_country:
                    account.hq_country = parts[-1]

        meta["enrichment_provenance"] = result.model_dump(mode="json")
        account.metadata_json = meta
        account.enrichment_status = "completed"
        account.last_enriched_at = result.fetched_at

        # Enrich linked contacts
        linked_contacts = list(
            db.scalars(
                select(Contact)
                .join(AccountContact, AccountContact.contact_id == Contact.id)
                .where(
                    AccountContact.account_id == account.id,
                    Contact.organization_id == organization_id,
                    Contact.deleted_at.is_(None),
                )
            ).all()
        )
        for contact in linked_contacts:
            full_name = " ".join(p for p in (contact.first_name, contact.last_name) if p) or None
            limiter.check_and_record(active_provider.name)
            c_res = active_provider.enrich_contact(
                email=contact.normalized_email or contact.email,
                full_name=full_name,
                company_domain=account.normalized_domain,
            )
            c_meta = dict(contact.metadata_json or {})
            if "original_imported" not in c_meta:
                c_meta["original_imported"] = {
                    "title": contact.title,
                    "department": contact.department,
                    "seniority": contact.seniority,
                    "linkedin_url": contact.linkedin_url,
                }
            if not contact.title and isinstance(c_res.job_title.value, str):
                contact.title = normalize_job_title(c_res.job_title.value)
            if not contact.linkedin_url and isinstance(c_res.professional_profile_url.value, str):
                contact.linkedin_url = c_res.professional_profile_url.value
            dept, sen = infer_department_and_seniority(
                contact.title,
                contact.department
                or (c_res.department.value if isinstance(c_res.department.value, str) else None),
                contact.seniority
                or (c_res.seniority.value if isinstance(c_res.seniority.value, str) else None),
            )
            if not contact.department:
                contact.department = dept
            if not contact.seniority:
                contact.seniority = sen
            c_meta["enrichment_provenance"] = c_res.model_dump(mode="json")
            contact.metadata_json = c_meta

        history = EnrichmentHistory(
            organization_id=organization_id,
            account_id=account.id,
            provider=active_provider.name,
            status="completed",
            enriched_fields_json=result.model_dump(mode="json"),
            raw_payload_json={
                "provider": active_provider.name,
                "fetched_at": result.fetched_at.isoformat(),
                "source_url": result.source_url,
            },
        )
        db.add(history)

        db.add(
            AuditLog(
                organization_id=organization_id,
                actor_type="system",
                action="account.enrichment_completed",
                resource_type="account",
                resource_id=account.id,
                metadata_json={
                    "account_name": account.name,
                    "provider": active_provider.name,
                    "source_url": result.source_url,
                },
            )
        )
        record_activity_event(
            db,
            organization_id=organization_id,
            event_type="enrichment_completed",
            title="Enrichment completed",
            description=f"Enriched {account.name} via {active_provider.name}.",
            status="success",
            actor_type="worker",
            account_id=account.id,
            job_id=job.id if job else None,
            metadata={"account_name": account.name, "provider": active_provider.name},
        )

        if job:
            job.status = "completed"
            job.progress = 100
            job.finished_at = datetime.now(UTC)

        db.commit()
        db.refresh(history)

        from app.modules.scoring.service import recalculate_account_if_active_profile

        recalculate_account_if_active_profile(db, organization_id, account.id)
        return history

    except Exception as exc:
        db.rollback()
        acc = db.scalar(select(Account).where(Account.id == account_id))
        if acc:
            acc.enrichment_status = "failed"
        failed_hist = EnrichmentHistory(
            organization_id=organization_id,
            account_id=account_id,
            provider=active_provider.name,
            status="failed",
            error_message=str(exc),
        )
        db.add(failed_hist)
        db.add(
            AuditLog(
                organization_id=organization_id,
                actor_type="system",
                action="account.enrichment_failed",
                resource_type="account",
                resource_id=account_id,
                metadata_json={"provider": active_provider.name, "error": str(exc)},
            )
        )
        if job:
            job_row = db.scalar(select(BackgroundJob).where(BackgroundJob.id == job.id))
            if job_row:
                job_row.status = "failed"
                job_row.error_message = str(exc)
                job_row.finished_at = datetime.now(UTC)
        db.commit()
        raise
