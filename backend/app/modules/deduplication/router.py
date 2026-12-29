import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.database.models import Account, DeduplicationMatch, MergeHistory
from app.database.session import get_db
from app.modules.auth.context import AuthContext
from app.modules.auth.dependencies import (
    get_auth_context,
    require_permission,
    require_writable_org,
)
from app.modules.auth.permissions import Permission
from app.modules.deduplication.schemas import (
    ApproveMergeRequest,
    DuplicateMatchDetailResponse,
    DuplicateMatchSummary,
    MatchStatusFilter,
    MergeHistoryResponse,
    ScanDuplicatesRequest,
)
from app.modules.deduplication.service import (
    SAFE_EXACT_MATCH_TYPES,
    approve_merge,
    build_merge_preview,
    reject_match,
    scan_account_duplicates,
)

router = APIRouter(prefix="/deduplication", tags=["deduplication"])


def _to_match_summary(db: Session, m: DeduplicationMatch) -> DuplicateMatchSummary:
    src = db.scalar(select(Account).where(Account.id == m.source_account_id))
    tgt = db.scalar(select(Account).where(Account.id == m.matched_account_id))
    return DuplicateMatchSummary(
        id=str(m.id),
        match_type=m.match_type,
        confidence=m.confidence,
        status=m.status,
        is_safe_exact=m.match_type in SAFE_EXACT_MATCH_TYPES,
        source_account_id=str(m.source_account_id),
        source_account_name=src.name if src else "Unknown",
        source_domain=src.normalized_domain if src else None,
        matched_account_id=str(m.matched_account_id),
        matched_account_name=tgt.name if tgt else "Unknown",
        matched_domain=tgt.normalized_domain if tgt else None,
        created_at=m.created_at,
        resolved_at=m.resolved_at,
    )


@router.post("/scan", response_model=list[DuplicateMatchSummary])
def run_duplicate_scan(
    payload: ScanDuplicatesRequest = ScanDuplicatesRequest(),
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ACCOUNTS_ENRICH)),
    db: Session = Depends(get_db),
) -> list[DuplicateMatchSummary]:
    """Scan organization accounts for exact and configurable fuzzy duplicates."""
    matches = scan_account_duplicates(
        db,
        organization_id=ctx.organization.id,
        fuzzy_threshold=payload.fuzzy_threshold,
    )
    return [_to_match_summary(db, m) for m in matches]


@router.get("/matches", response_model=list[DuplicateMatchSummary])
def list_duplicate_matches(
    status: MatchStatusFilter = Query(default="pending"),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[DuplicateMatchSummary]:
    """List tenant-scoped duplicate candidates."""
    filters = [DeduplicationMatch.organization_id == ctx.organization.id]
    if status != "all":
        filters.append(DeduplicationMatch.status == status)
    matches = list(
        db.scalars(
            select(DeduplicationMatch)
            .where(*filters)
            .order_by(desc(DeduplicationMatch.confidence), desc(DeduplicationMatch.created_at))
        ).all()
    )
    return [_to_match_summary(db, m) for m in matches]


@router.get("/matches/{match_id}", response_model=DuplicateMatchDetailResponse)
def get_duplicate_match_detail(
    match_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> DuplicateMatchDetailResponse:
    """Get match details and a non-destructive field-by-field merge preview."""
    match = db.scalar(
        select(DeduplicationMatch).where(
            DeduplicationMatch.id == match_id,
            DeduplicationMatch.organization_id == ctx.organization.id,
        )
    )
    if match is None:
        raise AppError(
            code="MATCH_NOT_FOUND", message="Duplicate match not found.", status_code=404
        )

    summary = _to_match_summary(db, match)
    preview = build_merge_preview(db, ctx.organization.id, match)
    return DuplicateMatchDetailResponse(**summary.model_dump(), merge_preview=preview)


@router.post("/matches/{match_id}/approve", response_model=MergeHistoryResponse)
def approve_duplicate_merge(
    match_id: uuid.UUID,
    payload: ApproveMergeRequest = ApproveMergeRequest(),
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ACCOUNTS_ENRICH)),
    db: Session = Depends(get_db),
) -> MergeHistoryResponse:
    """Approve and execute a transaction-safe merge, preserving merge history."""
    prim_uuid = uuid.UUID(payload.primary_account_id) if payload.primary_account_id else None
    history = approve_merge(
        db,
        organization_id=ctx.organization.id,
        match_id=match_id,
        actor_user_id=ctx.user_profile.id if ctx.user_profile else None,
        primary_account_id=prim_uuid,
    )
    return MergeHistoryResponse(
        id=str(history.id),
        primary_account_id=str(history.primary_account_id),
        merged_account_id=str(history.merged_account_id) if history.merged_account_id else None,
        merged_by_user_id=str(history.merged_by_user_id) if history.merged_by_user_id else None,
        merge_snapshot_json=history.merge_snapshot_json,
        created_at=history.created_at,
    )


@router.post("/matches/{match_id}/reject", response_model=DuplicateMatchSummary)
def reject_duplicate_match(
    match_id: uuid.UUID,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ACCOUNTS_ENRICH)),
    db: Session = Depends(get_db),
) -> DuplicateMatchSummary:
    """Reject/dismiss a duplicate candidate without modifying accounts."""
    match = reject_match(
        db,
        organization_id=ctx.organization.id,
        match_id=match_id,
        actor_user_id=ctx.user_profile.id if ctx.user_profile else None,
    )
    return _to_match_summary(db, match)


@router.get("/merge-history", response_model=list[MergeHistoryResponse])
def list_merge_history(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[MergeHistoryResponse]:
    """List immutable merge history records for the organization."""
    rows = list(
        db.scalars(
            select(MergeHistory)
            .where(MergeHistory.organization_id == ctx.organization.id)
            .order_by(desc(MergeHistory.created_at))
        ).all()
    )
    return [
        MergeHistoryResponse(
            id=str(r.id),
            primary_account_id=str(r.primary_account_id),
            merged_account_id=str(r.merged_account_id) if r.merged_account_id else None,
            merged_by_user_id=str(r.merged_by_user_id) if r.merged_by_user_id else None,
            merge_snapshot_json=r.merge_snapshot_json,
            created_at=r.created_at,
        )
        for r in rows
    ]
