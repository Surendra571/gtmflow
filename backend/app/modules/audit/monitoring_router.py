"""Immutable audit log API and tenant-scoped operational monitoring endpoints."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.modules.audit.service import (
    get_monitoring_summary_for_org,
    list_audit_logs_for_org,
)
from app.modules.auth.context import AuthContext
from app.modules.auth.dependencies import get_auth_context

router = APIRouter(tags=["audit", "monitoring"])


class AuditLogResponse(BaseModel):
    id: str
    organization_id: str
    actor_user_id: str | None = None
    actor_email: str | None = None
    actor_type: str
    action: str
    resource_type: str
    resource_id: str | None = None
    metadata_json: dict[str, Any] | None = None
    ip_address: str | None = None
    created_at: datetime


class PaginatedAuditLogResponse(BaseModel):
    items: list[AuditLogResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


@router.get("/audit-logs", response_model=PaginatedAuditLogResponse)
def list_audit_logs(
    category: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> PaginatedAuditLogResponse:
    """List immutable, redacted audit logs scoped to the authenticated organization."""
    rows, total = list_audit_logs_for_org(
        db,
        ctx.organization.id,
        category=category,
        search=search,
        page=page,
        page_size=page_size,
    )
    items = [
        AuditLogResponse(
            id=str(log.id),
            organization_id=str(log.organization_id),
            actor_user_id=str(log.actor_user_id) if log.actor_user_id else None,
            actor_email=actor_email,
            actor_type=log.actor_type,
            action=log.action,
            resource_type=log.resource_type,
            resource_id=str(log.resource_id) if log.resource_id else None,
            metadata_json=log.metadata_json,
            ip_address=log.ip_address,
            created_at=log.created_at,
        )
        for log, actor_email in rows
    ]
    return PaginatedAuditLogResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/monitoring/summary")
def get_monitoring_summary(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return tenant-scoped operational monitoring metrics."""
    return get_monitoring_summary_for_org(db, ctx.organization.id)
