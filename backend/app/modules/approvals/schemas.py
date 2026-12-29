import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

ApprovalType = Literal[
    "ai_research_review",
    "account_qualification_review",
    "contact_update_review",
    "crm_sync_approval",
]

ApprovalStatus = Literal[
    "pending",
    "approved",
    "rejected",
    "changes_requested",
    "expired",
    "cancelled",
]

ApprovalDecisionAction = Literal["approved", "rejected", "changes_requested", "cancelled"]


class ApprovalCreateRequest(BaseModel):
    account_id: uuid.UUID
    approval_type: ApprovalType = "account_qualification_review"
    assigned_reviewer_id: uuid.UUID | None = None
    ai_research_id: uuid.UUID | None = None
    summary: str | None = None
    proposed_changes: dict[str, Any] = Field(default_factory=dict)


class ApprovalDecisionRequest(BaseModel):
    action: ApprovalDecisionAction
    notes: str | None = None


class ApprovalActionItem(BaseModel):
    id: str
    actor_user_id: str
    actor_name: str | None
    action: str
    notes: str | None
    snapshot_json: dict[str, Any]
    created_at: datetime


class ApprovalSummaryResponse(BaseModel):
    id: str
    organization_id: str
    account_id: str
    account_name: str
    account_domain: str | None
    icp_score: int | None
    icp_tier: str | None
    approval_type: str
    status: str
    assigned_reviewer_id: str | None
    assigned_reviewer_name: str | None
    summary: str | None
    crm_sync_eligible: bool
    created_at: datetime
    updated_at: datetime


class ApprovalDetailResponse(ApprovalSummaryResponse):
    ai_research: dict[str, Any] | None = None
    sources: list[dict[str, Any]] = []
    buying_signals: list[dict[str, Any]] = []
    icp_explanation: dict[str, Any] | None = None
    proposed_changes: dict[str, Any] | None = None
    approved_snapshot_hash: str | None = None
    history: list[ApprovalActionItem] = []


class PaginatedApprovalsResponse(BaseModel):
    items: list[ApprovalSummaryResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
