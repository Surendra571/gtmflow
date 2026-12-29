import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.database.models import Account, IcpProfile, LeadScore, ScoringRule
from app.database.session import get_db
from app.modules.auth.context import AuthContext
from app.modules.auth.dependencies import (
    get_auth_context,
    require_permission,
    require_writable_org,
)
from app.modules.auth.permissions import Permission
from app.modules.scoring.engine import score_to_category
from app.modules.scoring.schemas import (
    IcpProfileCreate,
    IcpProfileResponse,
    IcpProfileUpdate,
    LeadScoreResponse,
    RuleContributionResponse,
    ScoreExplanationResponse,
    ScoringRuleCreate,
    ScoringRuleResponse,
    ScoringRuleUpdate,
)
from app.modules.scoring.service import (
    evaluate_and_persist_account_score,
    resolve_profile_for_org,
    seed_default_rules_for_profile,
)

router = APIRouter(prefix="/scoring", tags=["scoring"])


def _rule_to_response(r: ScoringRule) -> ScoringRuleResponse:
    return ScoringRuleResponse(
        id=str(r.id),
        icp_profile_id=str(r.icp_profile_id),
        name=r.name,
        rule_type=r.rule_type,
        config_json=r.config_json,
        weight=r.weight,
        is_enabled=r.is_enabled,
    )


def _profile_to_response(db: Session, p: IcpProfile) -> IcpProfileResponse:
    rules = list(
        db.scalars(
            select(ScoringRule)
            .where(ScoringRule.icp_profile_id == p.id)
            .order_by(ScoringRule.created_at.asc())
        ).all()
    )
    return IcpProfileResponse(
        id=str(p.id),
        organization_id=str(p.organization_id),
        name=p.name,
        description=p.description,
        is_active=p.is_active,
        rules=[_rule_to_response(r) for r in rules],
    )


def _lead_score_to_response(ls: LeadScore) -> LeadScoreResponse:
    bd = ls.breakdown_json or {}
    _, default_cat = score_to_category(ls.score)
    return LeadScoreResponse(
        id=str(ls.id),
        account_id=str(ls.account_id),
        icp_profile_id=str(ls.icp_profile_id),
        score=ls.score,
        tier=ls.tier,
        category=str(bd.get("category", default_cat)),
        qualifies=bool(bd.get("qualifies", ls.score >= 60)),
        raw_points=int(bd.get("raw_points", ls.score)),
        max_possible_points=int(bd.get("max_possible_points", 100)),
        contributions=[RuleContributionResponse(**c) for c in bd.get("contributions", [])],
        calculated_at=ls.calculated_at,
    )


@router.get("/profiles", response_model=list[IcpProfileResponse])
def list_icp_profiles(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[IcpProfileResponse]:
    """List all ICP profiles for the organization."""
    profiles = list(
        db.scalars(
            select(IcpProfile)
            .where(
                IcpProfile.organization_id == ctx.organization.id,
                IcpProfile.deleted_at.is_(None),
            )
            .order_by(desc(IcpProfile.is_active), desc(IcpProfile.created_at))
        ).all()
    )
    return [_profile_to_response(db, p) for p in profiles]


@router.post("/profiles", response_model=IcpProfileResponse, status_code=status.HTTP_201_CREATED)
def create_icp_profile(
    payload: IcpProfileCreate,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ICP_CONFIGURE)),
    db: Session = Depends(get_db),
) -> IcpProfileResponse:
    """Create a deterministic ICP profile (Administrator only)."""
    profile = IcpProfile(
        organization_id=ctx.organization.id,
        name=payload.name.strip(),
        description=payload.description,
        is_active=payload.is_active,
    )
    db.add(profile)
    db.flush()
    if payload.seed_defaults:
        seed_default_rules_for_profile(db, ctx.organization.id, profile)
    db.commit()
    db.refresh(profile)
    return _profile_to_response(db, profile)


@router.patch("/profiles/{profile_id}", response_model=IcpProfileResponse)
def update_icp_profile(
    profile_id: uuid.UUID,
    payload: IcpProfileUpdate,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ICP_CONFIGURE)),
    db: Session = Depends(get_db),
) -> IcpProfileResponse:
    """Edit ICP profile metadata or active flag (Administrator only)."""
    profile = resolve_profile_for_org(db, ctx.organization.id, profile_id)
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(profile, k, v)
    db.commit()
    db.refresh(profile)
    return _profile_to_response(db, profile)


@router.post(
    "/profiles/{profile_id}/rules",
    response_model=ScoringRuleResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_scoring_rule(
    profile_id: uuid.UUID,
    payload: ScoringRuleCreate,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ICP_CONFIGURE)),
    db: Session = Depends(get_db),
) -> ScoringRuleResponse:
    """Add a deterministic rule to an ICP profile (Administrator only)."""
    profile = resolve_profile_for_org(db, ctx.organization.id, profile_id)
    rule = ScoringRule(
        organization_id=ctx.organization.id,
        icp_profile_id=profile.id,
        name=payload.name,
        rule_type=payload.rule_type,
        config_json=payload.config_json,
        weight=payload.weight,
        is_enabled=payload.is_enabled,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return _rule_to_response(rule)


@router.patch("/rules/{rule_id}", response_model=ScoringRuleResponse)
def update_scoring_rule(
    rule_id: uuid.UUID,
    payload: ScoringRuleUpdate,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ICP_CONFIGURE)),
    db: Session = Depends(get_db),
) -> ScoringRuleResponse:
    """Enable/disable a rule or update its weight and configuration (Administrator only)."""
    rule = db.scalar(
        select(ScoringRule).where(
            ScoringRule.id == rule_id,
            ScoringRule.organization_id == ctx.organization.id,
        )
    )
    if rule is None:
        raise AppError(code="RULE_NOT_FOUND", message="Scoring rule not found.", status_code=404)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(rule, k, v)
    db.commit()
    db.refresh(rule)
    return _rule_to_response(rule)


@router.post("/accounts/{account_id}/evaluate", response_model=LeadScoreResponse)
def evaluate_account(
    account_id: uuid.UUID,
    icp_profile_id: uuid.UUID | None = Query(default=None),
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ACCOUNTS_ENRICH)),
    db: Session = Depends(get_db),
) -> LeadScoreResponse:
    """Deterministically evaluate an account and store LeadScore history."""
    account = db.scalar(
        select(Account).where(
            Account.id == account_id,
            Account.organization_id == ctx.organization.id,
            Account.deleted_at.is_(None),
        )
    )
    if account is None:
        raise AppError(code="ACCOUNT_NOT_FOUND", message="Account not found.", status_code=404)
    profile = resolve_profile_for_org(db, ctx.organization.id, icp_profile_id)
    ls = evaluate_and_persist_account_score(db, ctx.organization.id, account, profile)
    return _lead_score_to_response(ls)


@router.post("/profiles/{profile_id}/recalculate", response_model=dict[str, int])
def recalculate_profile_scores(
    profile_id: uuid.UUID,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ACCOUNTS_ENRICH)),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    """Recalculate deterministic ICP scores for all active organization accounts."""
    profile = resolve_profile_for_org(db, ctx.organization.id, profile_id)
    accounts = list(
        db.scalars(
            select(Account).where(
                Account.organization_id == ctx.organization.id,
                Account.deleted_at.is_(None),
            )
        ).all()
    )
    for acc in accounts:
        evaluate_and_persist_account_score(db, ctx.organization.id, acc, profile)
    return {"recalculated_count": len(accounts)}


@router.get("/accounts/{account_id}/explanation", response_model=ScoreExplanationResponse)
def get_account_score_explanation(
    account_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ScoreExplanationResponse:
    """Transparent score explanation API returning latest breakdown and score history."""
    account = db.scalar(
        select(Account).where(
            Account.id == account_id,
            Account.organization_id == ctx.organization.id,
            Account.deleted_at.is_(None),
        )
    )
    if account is None:
        raise AppError(code="ACCOUNT_NOT_FOUND", message="Account not found.", status_code=404)

    history = list(
        db.scalars(
            select(LeadScore)
            .where(
                LeadScore.organization_id == ctx.organization.id,
                LeadScore.account_id == account.id,
            )
            .order_by(desc(LeadScore.calculated_at), desc(LeadScore.created_at))
        ).all()
    )
    mapped = [_lead_score_to_response(h) for h in history]
    return ScoreExplanationResponse(
        account_id=str(account.id),
        account_name=account.name,
        latest_score=mapped[0] if mapped else None,
        history=mapped,
    )
