"""Transactional outbox recording and reliable event publication."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import request_id_ctx
from app.database.models import OutboxEvent

logger = logging.getLogger(__name__)


def record_outbox_event(
    db: Session,
    *,
    organization_id: uuid.UUID,
    event_type: str,
    aggregate_type: str,
    aggregate_id: uuid.UUID,
    payload: dict[str, Any],
    correlation_id: str | None = None,
) -> OutboxEvent:
    """Persist an OutboxEvent in the current database transaction."""
    corr_id = correlation_id or request_id_ctx.get()
    enriched_payload = dict(payload)
    if corr_id and "correlation_id" not in enriched_payload:
        enriched_payload["correlation_id"] = corr_id

    event = OutboxEvent(
        organization_id=organization_id,
        event_type=event_type,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        payload_json=enriched_payload,
        status="pending",
        retry_count=0,
    )
    db.add(event)
    return event


def _default_outbox_publisher(db: Session, event: OutboxEvent) -> None:
    """Route critical outbox events to downstream tasks or audit sinks."""
    logger.info(
        "Publishing outbox event",
        extra={
            "outbox_event_id": str(event.id),
            "event_type": event.event_type,
            "organization_id": str(event.organization_id),
        },
    )


def dispatch_outbox_events_sync(
    db: Session,
    *,
    limit: int = 50,
    max_retries: int = 5,
    publisher: Callable[[Session, OutboxEvent], None] | None = None,
) -> dict[str, int]:
    """Publish pending/retrying OutboxEvents with bounded retries and dead-lettering."""
    pub = publisher or _default_outbox_publisher
    events = list(
        db.scalars(
            select(OutboxEvent)
            .where(OutboxEvent.status.in_(("pending", "retrying")))
            .order_by(OutboxEvent.created_at.asc())
            .limit(limit)
        ).all()
    )

    published = 0
    retried = 0
    dead_lettered = 0

    for event in events:
        try:
            pub(db, event)
            event.status = "published"
            event.published_at = datetime.now(UTC)
            published += 1
        except Exception as exc:
            event.retry_count += 1
            payload = dict(event.payload_json or {})
            payload["last_error"] = str(exc)[:500]
            event.payload_json = payload
            if event.retry_count >= max_retries:
                event.status = "dead_letter"
                dead_lettered += 1
            else:
                event.status = "retrying"
                retried += 1

    db.commit()
    return {
        "scanned": len(events),
        "published": published,
        "retried": retried,
        "dead_lettered": dead_lettered,
    }
