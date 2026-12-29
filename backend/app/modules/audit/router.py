import math
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.database.models import Account, ActivityEvent
from app.database.session import get_db
from app.modules.auth.context import AuthContext
from app.modules.auth.dependencies import get_auth_context

router = APIRouter(prefix="/activity", tags=["activity"])


class ActivityEventResponse(BaseModel):
    id: str
    organization_id: str
    event_type: str
    title: str
    description: str
    account_id: str | None
    account_name: str | None
    contact_id: str | None
    actor_type: str
    actor_id: str | None
    job_id: str | None
    status: str
    metadata: dict | None
    created_at: datetime


class PaginatedActivityResponse(BaseModel):
    items: list[ActivityEventResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


def _to_response(db: Session, evt: ActivityEvent) -> ActivityEventResponse:
    acc_name: str | None = None
    if evt.account_id is not None:
        acc_name = db.scalar(select(Account.name).where(Account.id == evt.account_id))
    elif evt.metadata_json and isinstance(evt.metadata_json, dict):
        raw_name = evt.metadata_json.get("account_name")
        if isinstance(raw_name, str):
            acc_name = raw_name

    return ActivityEventResponse(
        id=str(evt.id),
        organization_id=str(evt.organization_id),
        event_type=evt.event_type,
        title=evt.title,
        description=evt.description,
        account_id=str(evt.account_id) if evt.account_id else None,
        account_name=acc_name,
        contact_id=str(evt.contact_id) if evt.contact_id else None,
        actor_type=evt.actor_type,
        actor_id=str(evt.actor_id) if evt.actor_id else None,
        job_id=str(evt.job_id) if evt.job_id else None,
        status=evt.status,
        metadata=evt.metadata_json,
        created_at=evt.created_at,
    )


@router.get("", response_model=PaginatedActivityResponse)
def list_activity_events(
    event_type: str | None = Query(default=None),
    status: str | None = Query(default=None),
    account_id: uuid.UUID | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> PaginatedActivityResponse:
    """List tenant-scoped activity events with pagination and filtering."""
    filters = [ActivityEvent.organization_id == ctx.organization.id]
    if event_type:
        filters.append(ActivityEvent.event_type == event_type)
    if status:
        filters.append(ActivityEvent.status == status)
    if account_id:
        filters.append(ActivityEvent.account_id == account_id)
    if date_from:
        filters.append(ActivityEvent.created_at >= date_from)
    if date_to:
        filters.append(ActivityEvent.created_at <= date_to)
    if search:
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                ActivityEvent.title.ilike(term),
                ActivityEvent.description.ilike(term),
            )
        )

    total = db.scalar(select(func.count()).select_from(ActivityEvent).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(ActivityEvent)
            .where(*filters)
            .order_by(desc(ActivityEvent.created_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return PaginatedActivityResponse(
        items=[_to_response(db, r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/accounts/{account_id}", response_model=PaginatedActivityResponse)
def get_account_activity_history(
    account_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> PaginatedActivityResponse:
    """Return activity history for a specific account within the organization."""
    account = db.scalar(
        select(Account.id).where(
            Account.id == account_id,
            Account.organization_id == ctx.organization.id,
            Account.deleted_at.is_(None),
        )
    )
    if account is None:
        raise AppError(code="ACCOUNT_NOT_FOUND", message="Account not found.", status_code=404)

    filters = [
        ActivityEvent.organization_id == ctx.organization.id,
        ActivityEvent.account_id == account_id,
    ]
    total = db.scalar(select(func.count()).select_from(ActivityEvent).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(ActivityEvent)
            .where(*filters)
            .order_by(desc(ActivityEvent.created_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return PaginatedActivityResponse(
        items=[_to_response(db, r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )
