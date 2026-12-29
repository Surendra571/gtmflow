"""Webhook ingress (signature-verified) and tenant-scoped delivery history API."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.database.models import WebhookEvent
from app.database.session import get_db
from app.modules.auth.context import AuthContext
from app.modules.auth.dependencies import get_auth_context
from app.modules.webhooks.service import ingest_webhook_event
from app.modules.webhooks.signatures import verify_provider_webhook_signature

router = APIRouter(tags=["webhooks"])


class WebhookIngestResponse(BaseModel):
    received: bool
    deduplicated: bool
    event_id: str
    external_event_id: str
    status: str


class WebhookEventResponse(BaseModel):
    id: str
    provider: str
    external_event_id: str
    event_type: str
    status: str
    error_message: str | None = None
    processed_at: datetime | None = None
    created_at: datetime


@router.post(
    "/webhooks/{provider}",
    response_model=WebhookIngestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def receive_provider_webhook(
    provider: str,
    request: Request,
    db: Session = Depends(get_db),
) -> WebhookIngestResponse:
    """Receive, cryptographically verify, deduplicate, and queue a provider webhook."""
    raw_body = await request.body()
    settings = get_settings()
    verify_provider_webhook_signature(
        provider=provider,
        raw_body=raw_body,
        headers=dict(request.headers),
        settings=settings,
    )

    try:
        parsed: Any = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        raise AppError(
            code="INVALID_WEBHOOK_PAYLOAD",
            message="Webhook body must be valid JSON.",
            status_code=400,
        ) from exc

    payload = parsed[0] if isinstance(parsed, list) and parsed else parsed
    if not isinstance(payload, dict):
        raise AppError(
            code="INVALID_WEBHOOK_PAYLOAD",
            message="Webhook JSON payload must be an object.",
            status_code=400,
        )

    external_event_id = str(
        payload.get("eventId")
        or payload.get("event_id")
        or payload.get("id")
        or request.headers.get("svix-id")
        or uuid.uuid4()
    )
    event_type = str(
        payload.get("subscriptionType")
        or payload.get("type")
        or payload.get("event_type")
        or "unknown"
    )

    event, deduplicated = ingest_webhook_event(
        db,
        provider=provider.lower(),
        external_event_id=external_event_id,
        event_type=event_type,
        payload=payload,
    )
    return WebhookIngestResponse(
        received=True,
        deduplicated=deduplicated,
        event_id=str(event.id),
        external_event_id=event.external_event_id,
        status=event.status,
    )


@router.get("/webhooks/events", response_model=list[WebhookEventResponse])
def list_webhook_events(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[WebhookEventResponse]:
    """List tenant-scoped webhook deliveries and statuses."""
    rows = list(
        db.scalars(
            select(WebhookEvent)
            .where(WebhookEvent.organization_id == ctx.organization.id)
            .order_by(desc(WebhookEvent.created_at))
            .limit(50)
        ).all()
    )
    return [
        WebhookEventResponse(
            id=str(r.id),
            provider=r.provider,
            external_event_id=r.external_event_id,
            event_type=r.event_type,
            status=r.status,
            error_message=r.error_message,
            processed_at=r.processed_at,
            created_at=r.created_at,
        )
        for r in rows
    ]
