"""Webhook ingestion, deduplication, status tracking, and idempotent processing."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.database.models import ActivityEvent, CrmConnection, Organization, WebhookEvent
from app.modules.audit.redaction import redact_sensitive_data
from app.modules.jobs.reliability import enqueue_job

logger = logging.getLogger(__name__)


class WebhookTransientError(Exception):
    """Raised when webhook processing hits a transient error and should retry."""


def resolve_org_id_for_webhook(
    db: Session,
    *,
    provider: str,
    payload: dict[str, Any],
) -> uuid.UUID:
    """Resolve tenant organization_id from webhook payload or active CRM connection."""
    raw_org = payload.get("organization_id")
    if raw_org:
        try:
            org_uuid = uuid.UUID(str(raw_org))
            org = db.scalar(select(Organization).where(Organization.id == org_uuid))
            if org is not None and not org.is_demo:
                return org.id
        except ValueError:
            pass

    if provider == "hubspot":
        portal_id = payload.get("portalId") or payload.get("portal_id")
        if portal_id is not None:
            conn = db.scalar(
                select(CrmConnection).where(
                    CrmConnection.provider == "hubspot",
                    CrmConnection.portal_id == str(portal_id),
                    CrmConnection.is_active.is_(True),
                )
            )
            if conn is not None:
                return conn.organization_id

    raise AppError(
        code="WEBHOOK_TENANT_UNRESOLVED",
        message="Unable to resolve tenant organization for webhook delivery.",
        status_code=400,
    )


def ingest_webhook_event(
    db: Session,
    *,
    provider: str,
    external_event_id: str,
    event_type: str,
    payload: dict[str, Any],
    dispatch_fn: Any = None,
) -> tuple[WebhookEvent, bool]:
    """Store incoming webhook event and enqueue async processing if not a duplicate.

    Returns (event, deduplicated).
    """
    existing = db.scalar(
        select(WebhookEvent).where(
            WebhookEvent.provider == provider,
            WebhookEvent.external_event_id == external_event_id,
        )
    )
    if existing is not None:
        logger.info(
            "Duplicate webhook delivery ignored",
            extra={"provider": provider, "external_event_id": external_event_id},
        )
        return existing, True

    org_id = resolve_org_id_for_webhook(db, provider=provider, payload=payload)
    safe_payload = redact_sensitive_data(payload)

    event = WebhookEvent(
        organization_id=org_id,
        provider=provider,
        external_event_id=external_event_id,
        event_type=event_type,
        payload_json=safe_payload,
        status="received",
    )
    db.add(event)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        dup = db.scalar(
            select(WebhookEvent).where(
                WebhookEvent.provider == provider,
                WebhookEvent.external_event_id == external_event_id,
            )
        )
        if dup is not None:
            return dup, True
        raise

    db.refresh(event)

    enqueue_job(
        db,
        organization_id=org_id,
        job_type="webhook_process",
        task_name="webhooks.process_webhook_event",
        task_kwargs={"webhook_event_id": str(event.id)},
        target_type="webhook_event",
        target_id=event.id,
        idempotency_key=f"wh:{provider}:{external_event_id}",
        dispatch_fn=dispatch_fn,
    )
    return event, False


def process_webhook_event_sync(db: Session, webhook_event_id: uuid.UUID) -> WebhookEvent:
    """Process a stored WebhookEvent idempotently without repeated side effects."""
    event = db.scalar(select(WebhookEvent).where(WebhookEvent.id == webhook_event_id))
    if event is None:
        raise AppError(
            code="WEBHOOK_NOT_FOUND", message="Webhook event not found.", status_code=404
        )

    # Guard against repeated side effects on redelivery/retry
    if event.status == "processed":
        return event

    event.status = "processing"
    db.commit()

    try:
        db.add(
            ActivityEvent(
                organization_id=event.organization_id,
                event_type="automation_triggered",
                title=f"Webhook processed: {event.provider} ({event.event_type})",
                description=f"Processed external event {event.external_event_id}.",
                actor_type="webhook",
                status="success",
                metadata_json={
                    "provider": event.provider,
                    "external_event_id": event.external_event_id,
                    "event_type": event.event_type,
                },
            )
        )
        event.status = "processed"
        event.error_message = None
        event.processed_at = datetime.now(UTC)
        db.commit()
        db.refresh(event)
        return event
    except WebhookTransientError as exc:
        event.status = "retrying"
        event.error_message = str(exc)[:1000]
        db.commit()
        raise
    except Exception as exc:
        event.status = "failed"
        event.error_message = str(exc)[:1000]
        db.commit()
        raise
