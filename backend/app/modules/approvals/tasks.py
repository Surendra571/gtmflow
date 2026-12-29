"""Celery tasks for human-in-the-loop approval notifications."""

from __future__ import annotations

import logging
import uuid

import httpx
from sqlalchemy import select

from app.core.config import get_settings
from app.database.models import ActivityEvent, ApprovalRequest, OrganizationMembership, UserProfile
from app.database.session import SessionLocal
from app.modules.jobs.reliability import HardenedTask
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(
    name="approvals.send_approval_notification",
    base=HardenedTask,
    bind=True,
    autoretry_for=(OSError, ConnectionError, httpx.HTTPError),
    retry_backoff=True,
    retry_jitter=True,
    retry_backoff_max=300,
    max_retries=3,
)
def send_approval_notification_task(
    self,
    organization_id: str,
    approval_request_id: str,
) -> dict[str, str]:
    """Record in-app notification and dispatch Resend email alert when RESEND_API_KEY is set."""
    org_uuid = uuid.UUID(organization_id)
    req_uuid = uuid.UUID(approval_request_id)
    settings = get_settings()

    with SessionLocal() as db:
        req = db.scalar(
            select(ApprovalRequest).where(
                ApprovalRequest.id == req_uuid,
                ApprovalRequest.organization_id == org_uuid,
            )
        )
        if req is None:
            return {"approval_request_id": approval_request_id, "status": "not_found"}

        delivery_mode = "in_app_only"
        if settings.resend_api_key:
            recipients = list(
                db.scalars(
                    select(UserProfile.email)
                    .join(
                        OrganizationMembership,
                        OrganizationMembership.user_profile_id == UserProfile.id,
                    )
                    .where(
                        OrganizationMembership.organization_id == org_uuid,
                        OrganizationMembership.role.in_(("admin", "gtm_ops_manager")),
                    )
                ).all()
            )
            if recipients:
                resp = httpx.post(
                    "https://api.resend.com/emails",
                    headers={
                        "Authorization": f"Bearer {settings.resend_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "from": settings.resend_from_email,
                        "to": recipients[:10],
                        "subject": f"GTMFlow Approval Required: {req.approval_type}",
                        "text": (
                            f"An approval request ({req.id}) is waiting for human review.\n\n"
                            "Summary: "
                            f"{req.summary or 'Review AI research and CRM sync readiness.'}"
                        ),
                    },
                    timeout=15.0,
                )
                if resp.status_code >= 500 or resp.status_code == 429:
                    raise OSError(f"Resend transient error ({resp.status_code})")
                if resp.status_code < 400:
                    delivery_mode = "resend"
                else:
                    logger.warning(
                        "Resend rejected notification email",
                        extra={"status_code": resp.status_code},
                    )

        db.add(
            ActivityEvent(
                organization_id=org_uuid,
                event_type="approval_requested",
                title="Approval notification processed",
                description=f"Approval request {req.id} queued for human review ({delivery_mode}).",
                account_id=req.account_id,
                actor_type="worker",
                status="info",
                metadata_json={
                    "approval_request_id": str(req.id),
                    "delivery_mode": delivery_mode,
                },
            )
        )
        db.commit()
        logger.info(
            "Approval notification processed",
            extra={
                "approval_request_id": approval_request_id,
                "delivery_mode": delivery_mode,
            },
        )
        return {
            "approval_request_id": approval_request_id,
            "delivery_mode": delivery_mode,
            "status": "completed",
        }
