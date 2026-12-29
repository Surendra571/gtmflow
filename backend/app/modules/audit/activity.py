import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.database.models import ActivityEvent


def record_activity_event(
    db: Session,
    *,
    organization_id: uuid.UUID,
    event_type: str,
    title: str,
    description: str,
    status: str = "info",
    actor_type: str = "system",
    actor_id: uuid.UUID | None = None,
    account_id: uuid.UUID | None = None,
    contact_id: uuid.UUID | None = None,
    job_id: uuid.UUID | None = None,
    metadata: dict[str, Any] | None = None,
) -> ActivityEvent:
    """Persist a structured tenant-scoped activity event (caller owns commit)."""
    evt = ActivityEvent(
        organization_id=organization_id,
        event_type=event_type,
        title=title,
        description=description,
        status=status,
        actor_type=actor_type,
        actor_id=actor_id,
        account_id=account_id,
        contact_id=contact_id,
        job_id=job_id,
        metadata_json=metadata,
    )
    db.add(evt)
    return evt
