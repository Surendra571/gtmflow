import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.database.models import (
    Account,
    AiResearch,
    ApprovalAction,
    ApprovalRequest,
    AuditLog,
    UserProfile,
)
from app.modules.audit.activity import record_activity_event

TERMINAL_STATUSES = {"approved", "rejected", "expired", "cancelled"}


def build_canonical_snapshot(
    account: Account, proposed_changes: dict[str, Any] | None
) -> dict[str, Any]:
    """Construct the canonical snapshot hashed at approval time to prevent silent changes."""
    return {
        "account_id": str(account.id),
        "name": account.name,
        "normalized_domain": account.normalized_domain,
        "industry": account.industry,
        "employee_count": account.employee_count,
        "hq_country": account.hq_country,
        "icp_score": account.icp_score,
        "icp_tier": account.icp_tier,
        "proposed_changes": proposed_changes or {},
    }


def compute_snapshot_hash(snapshot: dict[str, Any]) -> str:
    encoded = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), default=str).encode(
        "utf-8"
    )
    return hashlib.sha256(encoded).hexdigest()


def create_approval_request(
    db: Session,
    *,
    organization_id: uuid.UUID,
    account: Account,
    approval_type: str = "ai_research_review",
    requested_by_user_id: uuid.UUID | None = None,
    assigned_reviewer_id: uuid.UUID | None = None,
    ai_research_id: uuid.UUID | None = None,
    summary: str | None = None,
    proposed_changes: dict[str, Any] | None = None,
    commit: bool = True,
) -> ApprovalRequest:
    """Create a pending human-in-the-loop approval request."""
    req = ApprovalRequest(
        organization_id=organization_id,
        account_id=account.id,
        requested_by_user_id=requested_by_user_id,
        assigned_reviewer_id=assigned_reviewer_id,
        ai_research_id=ai_research_id,
        approval_type=approval_type,
        status="pending",
        summary=summary or f"Review {account.name} before HubSpot CRM synchronization.",
        proposed_changes_json=proposed_changes
        or {
            "crm_action": "upsert_company_and_contacts",
            "fields": {
                "name": account.name,
                "domain": account.normalized_domain,
                "industry": account.industry,
                "icp_score": account.icp_score,
                "icp_tier": account.icp_tier,
            },
        },
        expires_at=datetime.now(UTC) + timedelta(days=14),
    )
    db.add(req)
    db.flush()

    record_activity_event(
        db,
        organization_id=organization_id,
        event_type="approval_requested",
        title="Approval requested",
        description=f"Queued {approval_type} for {account.name}.",
        status="warning",
        actor_type="system" if requested_by_user_id is None else "user",
        actor_id=requested_by_user_id,
        account_id=account.id,
        metadata={"approval_request_id": str(req.id), "approval_type": approval_type},
    )
    if commit:
        db.commit()
        db.refresh(req)
    return req


def decide_approval_request(
    db: Session,
    *,
    organization_id: uuid.UUID,
    request_id: uuid.UUID,
    actor_user: UserProfile,
    action: str,
    notes: str | None,
) -> ApprovalRequest:
    """Record an immutable human decision on an ApprovalRequest transactionally."""
    req = db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.id == request_id,
            ApprovalRequest.organization_id == organization_id,
        )
    )
    if req is None:
        raise AppError(
            code="APPROVAL_NOT_FOUND",
            message="Approval request not found.",
            status_code=404,
        )

    if (
        req.expires_at
        and req.expires_at.replace(tzinfo=UTC) < datetime.now(UTC)
        and req.status == "pending"
    ):
        req.status = "expired"
        db.commit()
        raise AppError(
            code="APPROVAL_EXPIRED",
            message="Approval request has expired.",
            status_code=409,
        )

    if req.status in TERMINAL_STATUSES:
        raise AppError(
            code="APPROVAL_ALREADY_DECIDED",
            message=f"Approval request is already '{req.status}' and cannot be changed.",
            status_code=409,
        )

    clean_notes = (notes or "").strip()
    if action in {"rejected", "changes_requested"} and not clean_notes:
        raise AppError(
            code="REASON_REQUIRED",
            message=f"A reason is required when marking an approval '{action}'.",
            status_code=422,
        )

    account = db.scalar(
        select(Account).where(
            Account.id == req.account_id,
            Account.organization_id == organization_id,
            Account.deleted_at.is_(None),
        )
    )
    if account is None:
        raise AppError(code="ACCOUNT_NOT_FOUND", message="Account not found.", status_code=404)

    snapshot = build_canonical_snapshot(account, req.proposed_changes_json)
    snapshot_hash = compute_snapshot_hash(snapshot)

    req.status = action
    if action == "approved":
        req.approved_snapshot_hash = snapshot_hash
        account.approval_status = "approved"
        event_type = "approval_granted"
        event_title = "Approval granted"
        event_status = "success"
    elif action == "rejected":
        account.approval_status = "rejected"
        event_type = "approval_rejected"
        event_title = "Approval rejected"
        event_status = "failed"
    elif action == "changes_requested":
        account.approval_status = "pending_review"
        event_type = "approval_requested"
        event_title = "Changes requested"
        event_status = "warning"
    else:
        event_type = "approval_rejected"
        event_title = "Approval cancelled"
        event_status = "info"

    db.add(
        ApprovalAction(
            organization_id=organization_id,
            approval_request_id=req.id,
            actor_user_id=actor_user.id,
            action=action,
            notes=clean_notes or None,
            snapshot_json=snapshot,
        )
    )
    db.add(
        AuditLog(
            organization_id=organization_id,
            actor_user_id=actor_user.id,
            actor_type="user",
            action=f"approval.{action}",
            resource_type="approval_request",
            resource_id=req.id,
            metadata_json={"account_id": str(account.id), "notes": clean_notes},
        )
    )
    record_activity_event(
        db,
        organization_id=organization_id,
        event_type=event_type,
        title=event_title,
        description=f"{actor_user.email} marked {account.name} as '{action}'.",
        status=event_status,
        actor_type="user",
        actor_id=actor_user.id,
        account_id=account.id,
        metadata={"approval_request_id": str(req.id), "notes": clean_notes},
    )

    db.commit()
    db.refresh(req)
    return req


def verify_approval_for_crm_sync(
    db: Session,
    organization_id: uuid.UUID,
    account: Account,
) -> ApprovalRequest:
    """Verify an account has an untampered human approval before CRM synchronization."""
    if account.approval_status != "approved":
        raise AppError(
            code="APPROVAL_REQUIRED",
            message=f"Account '{account.name}' must be human-approved before CRM sync.",
            status_code=422,
        )

    approved_req = db.scalar(
        select(ApprovalRequest)
        .where(
            ApprovalRequest.organization_id == organization_id,
            ApprovalRequest.account_id == account.id,
            ApprovalRequest.status == "approved",
        )
        .order_by(desc(ApprovalRequest.updated_at))
    )
    if approved_req is None or not approved_req.approved_snapshot_hash:
        raise AppError(
            code="APPROVAL_REQUIRED",
            message="No valid approved snapshot found for account.",
            status_code=422,
        )

    current_snapshot = build_canonical_snapshot(account, approved_req.proposed_changes_json)
    current_hash = compute_snapshot_hash(current_snapshot)
    if current_hash != approved_req.approved_snapshot_hash:
        raise AppError(
            code="APPROVAL_STALE",
            message="Account data changed after approval. Re-approval is required before CRM sync.",
            status_code=409,
        )
    return approved_req


def get_latest_research_for_approval(
    db: Session,
    organization_id: uuid.UUID,
    req: ApprovalRequest,
) -> AiResearch | None:
    if req.ai_research_id is not None:
        return db.scalar(
            select(AiResearch).where(
                AiResearch.id == req.ai_research_id,
                AiResearch.organization_id == organization_id,
            )
        )
    return db.scalar(
        select(AiResearch)
        .where(
            AiResearch.organization_id == organization_id,
            AiResearch.account_id == req.account_id,
            AiResearch.status == "completed",
        )
        .order_by(desc(AiResearch.created_at))
    )
