"""Public demo overview endpoint and admin-only safe demo reset endpoint."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import (
    Account,
    ActivityEvent,
    AiResearch,
    ApprovalRequest,
    AutomationWorkflow,
    BackgroundJob,
    BuyingSignal,
    Contact,
    CrmSyncLog,
    Organization,
)
from app.database.session import get_db
from app.modules.audit.service import record_audit_log
from app.modules.auth.context import AuthContext
from app.modules.auth.dependencies import require_permission, require_writable_org
from app.modules.auth.permissions import Permission
from app.modules.demo.seed import FIVE_FICTIONAL_BUSINESSES, seed_demo_environment

router = APIRouter(prefix="/demo", tags=["demo"])


@router.get("/overview")
def get_public_demo_overview(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return public, read-only, fictional demo environment summary without requiring sign-in."""
    demo_org = db.scalar(
        select(Organization).where(
            Organization.is_demo.is_(True),
            Organization.deleted_at.is_(None),
        )
    )
    if demo_org is None:
        return {
            "available": False,
            "is_fictional": True,
            "read_only": True,
            "businesses": FIVE_FICTIONAL_BUSINESSES,
            "record_counts": {},
        }

    counts = {
        "accounts": int(
            db.scalar(select(func.count(Account.id)).where(Account.organization_id == demo_org.id))
            or 0
        ),
        "contacts": int(
            db.scalar(select(func.count(Contact.id)).where(Contact.organization_id == demo_org.id))
            or 0
        ),
        "buying_signals": int(
            db.scalar(
                select(func.count(BuyingSignal.id)).where(
                    BuyingSignal.organization_id == demo_org.id
                )
            )
            or 0
        ),
        "research_reports": int(
            db.scalar(
                select(func.count(AiResearch.id)).where(AiResearch.organization_id == demo_org.id)
            )
            or 0
        ),
        "approval_requests": int(
            db.scalar(
                select(func.count(ApprovalRequest.id)).where(
                    ApprovalRequest.organization_id == demo_org.id
                )
            )
            or 0
        ),
        "activity_events": int(
            db.scalar(
                select(func.count(ActivityEvent.id)).where(
                    ActivityEvent.organization_id == demo_org.id
                )
            )
            or 0
        ),
        "workflows": int(
            db.scalar(
                select(func.count(AutomationWorkflow.id)).where(
                    AutomationWorkflow.organization_id == demo_org.id
                )
            )
            or 0
        ),
        "crm_sync_logs": int(
            db.scalar(
                select(func.count(CrmSyncLog.id)).where(CrmSyncLog.organization_id == demo_org.id)
            )
            or 0
        ),
        "background_jobs": int(
            db.scalar(
                select(func.count(BackgroundJob.id)).where(
                    BackgroundJob.organization_id == demo_org.id
                )
            )
            or 0
        ),
    }

    return {
        "available": True,
        "demo_organization_id": str(demo_org.id),
        "demo_organization_name": demo_org.name,
        "is_fictional": True,
        "read_only": True,
        "disclaimer": (
            "All businesses, contacts, AI research reports, and HubSpot sync logs in Demo Mode "
            "are 100% fictional and simulated. No paid AI or live CRM calls are executed."
        ),
        "businesses": [
            {
                "name": b["name"],
                "industry": b["industry"],
                "employee_count": b["employee_count"],
                "domain": b["domain"],
            }
            for b in FIVE_FICTIONAL_BUSINESSES
        ],
        "record_counts": counts,
    }


@router.post("/reset")
def reset_public_demo(
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ORG_MANAGE)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Safely reset and re-seed ONLY the isolated fictional demo organization (Admin only)."""
    summary = seed_demo_environment(db, reset=True)
    record_audit_log(
        db,
        organization_id=ctx.organization.id,
        action="demo.reset",
        resource_type="demo_environment",
        actor_user_id=ctx.user_profile.id if ctx.user_profile else None,
        metadata={"summary": summary},
    )
    db.commit()
    return {
        "reset": True,
        "is_fictional": True,
        "summary": summary,
    }
