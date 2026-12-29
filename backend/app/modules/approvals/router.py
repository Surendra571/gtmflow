import math
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.database.models import (
    Account,
    AiResearchSource,
    ApprovalAction,
    ApprovalRequest,
    BuyingSignal,
    LeadScore,
    UserProfile,
)
from app.database.session import get_db
from app.modules.approvals.schemas import (
    ApprovalActionItem,
    ApprovalCreateRequest,
    ApprovalDecisionRequest,
    ApprovalDetailResponse,
    ApprovalStatus,
    ApprovalSummaryResponse,
    ApprovalType,
    PaginatedApprovalsResponse,
)
from app.modules.approvals.service import (
    create_approval_request,
    decide_approval_request,
    get_latest_research_for_approval,
    verify_approval_for_crm_sync,
)
from app.modules.auth.context import AuthContext
from app.modules.auth.dependencies import (
    get_auth_context,
    require_permission,
    require_writable_org,
)
from app.modules.auth.permissions import Permission

router = APIRouter(prefix="/approvals", tags=["approvals"])


def _to_summary(db: Session, req: ApprovalRequest) -> ApprovalSummaryResponse:
    acc = db.scalar(select(Account).where(Account.id == req.account_id))
    reviewer_name: str | None = None
    if req.assigned_reviewer_id:
        reviewer_name = db.scalar(
            select(UserProfile.full_name).where(UserProfile.id == req.assigned_reviewer_id)
        )

    sync_eligible = False
    if acc is not None and req.status == "approved":
        try:
            verify_approval_for_crm_sync(db, req.organization_id, acc)
            sync_eligible = True
        except AppError:
            sync_eligible = False

    return ApprovalSummaryResponse(
        id=str(req.id),
        organization_id=str(req.organization_id),
        account_id=str(req.account_id),
        account_name=acc.name if acc else "Unknown",
        account_domain=acc.normalized_domain if acc else None,
        icp_score=acc.icp_score if acc else None,
        icp_tier=acc.icp_tier if acc else None,
        approval_type=req.approval_type,
        status=req.status,
        assigned_reviewer_id=str(req.assigned_reviewer_id) if req.assigned_reviewer_id else None,
        assigned_reviewer_name=reviewer_name,
        summary=req.summary,
        crm_sync_eligible=sync_eligible,
        created_at=req.created_at,
        updated_at=req.updated_at,
    )


@router.get("", response_model=PaginatedApprovalsResponse)
def list_approvals(
    status: ApprovalStatus | None = Query(default=None),
    approval_type: ApprovalType | None = Query(default=None),
    reviewer_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> PaginatedApprovalsResponse:
    """List approval inbox items with filters for status, type, and reviewer."""
    filters = [ApprovalRequest.organization_id == ctx.organization.id]
    if status:
        filters.append(ApprovalRequest.status == status)
    if approval_type:
        filters.append(ApprovalRequest.approval_type == approval_type)
    if reviewer_id:
        filters.append(ApprovalRequest.assigned_reviewer_id == reviewer_id)

    total = db.scalar(select(func.count()).select_from(ApprovalRequest).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(ApprovalRequest)
            .where(*filters)
            .order_by(desc(ApprovalRequest.created_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return PaginatedApprovalsResponse(
        items=[_to_summary(db, r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )


@router.post("", response_model=ApprovalSummaryResponse, status_code=status.HTTP_201_CREATED)
def create_approval(
    payload: ApprovalCreateRequest,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.APPROVALS_MANAGE)),
    db: Session = Depends(get_db),
) -> ApprovalSummaryResponse:
    """Create a human-in-the-loop approval request."""
    account = db.scalar(
        select(Account).where(
            Account.id == payload.account_id,
            Account.organization_id == ctx.organization.id,
            Account.deleted_at.is_(None),
        )
    )
    if account is None:
        raise AppError(code="ACCOUNT_NOT_FOUND", message="Account not found.", status_code=404)

    req = create_approval_request(
        db,
        organization_id=ctx.organization.id,
        account=account,
        approval_type=payload.approval_type,
        requested_by_user_id=ctx.user_profile.id if ctx.user_profile else None,
        assigned_reviewer_id=payload.assigned_reviewer_id,
        ai_research_id=payload.ai_research_id,
        summary=payload.summary,
        proposed_changes=payload.proposed_changes or None,
        commit=True,
    )
    return _to_summary(db, req)


@router.get("/{request_id}", response_model=ApprovalDetailResponse)
def get_approval_detail(
    request_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ApprovalDetailResponse:
    """Get complete review context: research, sources, ICP explanation, and history."""
    req = db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.id == request_id,
            ApprovalRequest.organization_id == ctx.organization.id,
        )
    )
    if req is None:
        raise AppError(
            code="APPROVAL_NOT_FOUND",
            message="Approval request not found.",
            status_code=404,
        )

    summary = _to_summary(db, req)
    research = get_latest_research_for_approval(db, ctx.organization.id, req)

    sources = []
    if research is not None:
        src_rows = db.scalars(
            select(AiResearchSource).where(AiResearchSource.ai_research_id == research.id)
        ).all()
        sources = [
            {"title": s.title, "url": s.url, "snippet": s.snippet, "source_type": s.source_type}
            for s in src_rows
        ]

    signals = list(
        db.scalars(
            select(BuyingSignal).where(
                BuyingSignal.organization_id == ctx.organization.id,
                BuyingSignal.account_id == req.account_id,
            )
        ).all()
    )

    latest_score = db.scalar(
        select(LeadScore)
        .where(
            LeadScore.organization_id == ctx.organization.id,
            LeadScore.account_id == req.account_id,
        )
        .order_by(desc(LeadScore.calculated_at))
    )

    action_rows = db.execute(
        select(ApprovalAction, UserProfile)
        .join(UserProfile, UserProfile.id == ApprovalAction.actor_user_id)
        .where(
            ApprovalAction.organization_id == ctx.organization.id,
            ApprovalAction.approval_request_id == req.id,
        )
        .order_by(desc(ApprovalAction.created_at))
    ).all()

    return ApprovalDetailResponse(
        **summary.model_dump(),
        ai_research={
            "id": str(research.id),
            "model_name": research.model_name,
            "overview": research.overview,
            "business_model": research.business_model,
            "pain_points": research.pain_points_json,
            "outreach_angle": research.outreach_angle,
        }
        if research
        else None,
        sources=sources,
        buying_signals=[
            {
                "signal_type": s.signal_type,
                "title": s.title,
                "confidence": s.confidence,
                "evidence_snippet": s.evidence_snippet,
                "source_url": s.source_url,
            }
            for s in signals
        ],
        icp_explanation=latest_score.breakdown_json if latest_score else None,
        proposed_changes=req.proposed_changes_json,
        approved_snapshot_hash=req.approved_snapshot_hash,
        history=[
            ApprovalActionItem(
                id=str(act.id),
                actor_user_id=str(act.actor_user_id),
                actor_name=user.full_name or user.email,
                action=act.action,
                notes=act.notes,
                snapshot_json=act.snapshot_json,
                created_at=act.created_at,
            )
            for act, user in action_rows
        ],
    )


@router.post("/{request_id}/decision", response_model=ApprovalSummaryResponse)
def submit_approval_decision(
    request_id: uuid.UUID,
    payload: ApprovalDecisionRequest,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.APPROVALS_MANAGE)),
    db: Session = Depends(get_db),
) -> ApprovalSummaryResponse:
    """Human operator approves, rejects, requests changes, or cancels an approval request."""
    if ctx.user_profile is None:
        raise AppError(
            code="HUMAN_REVIEWER_REQUIRED",
            message="Only authenticated human users can submit approval decisions.",
            status_code=403,
        )

    req = decide_approval_request(
        db,
        organization_id=ctx.organization.id,
        request_id=request_id,
        actor_user=ctx.user_profile,
        action=payload.action,
        notes=payload.notes,
    )
    return _to_summary(db, req)
