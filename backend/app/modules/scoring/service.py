import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.database.models import (
    Account,
    AccountContact,
    BuyingSignal,
    Contact,
    IcpProfile,
    LeadScore,
    ScoringRule,
)
from app.modules.audit.activity import record_activity_event
from app.modules.scoring.engine import (
    AccountScoringInput,
    default_scoring_rules,
    evaluate_account_deterministically,
)


def seed_default_rules_for_profile(
    db: Session,
    organization_id: uuid.UUID,
    profile: IcpProfile,
) -> list[ScoringRule]:
    rules: list[ScoringRule] = []
    for item in default_scoring_rules():
        rule = ScoringRule(
            organization_id=organization_id,
            icp_profile_id=profile.id,
            name=item["name"],
            rule_type=item["rule_type"],
            config_json=item["config_json"],
            weight=item["weight"],
            is_enabled=item["is_enabled"],
        )
        db.add(rule)
        rules.append(rule)
    return rules


def build_account_scoring_input(
    db: Session,
    organization_id: uuid.UUID,
    account: Account,
) -> AccountScoringInput:
    """Gather normalized account fields, enrichment metadata, buying signals, and contacts."""
    meta = account.metadata_json or {}
    prov = meta.get("enrichment_provenance") or {}

    tech_field = (prov.get("technologies") or {}).get("value")
    technologies = [str(t) for t in tech_field] if isinstance(tech_field, list) else []

    hiring_field = (prov.get("hiring_indicators") or {}).get("value")
    has_hiring = bool(isinstance(hiring_field, list) and len(hiring_field) > 0)

    exp_field = (prov.get("expansion_indicators") or {}).get("value")
    funding_field = (prov.get("funding_info") or {}).get("value")
    has_funding_or_exp = bool(
        (isinstance(exp_field, list) and len(exp_field) > 0) or funding_field is not None
    )

    signals = list(
        db.scalars(
            select(BuyingSignal).where(
                BuyingSignal.organization_id == organization_id,
                BuyingSignal.account_id == account.id,
            )
        ).all()
    )
    for sig in signals:
        if sig.signal_type == "hiring":
            has_hiring = True
        if sig.signal_type in {"funding", "expansion"}:
            has_funding_or_exp = True

    contacts = list(
        db.scalars(
            select(Contact)
            .join(AccountContact, AccountContact.contact_id == Contact.id)
            .where(
                AccountContact.account_id == account.id,
                Contact.organization_id == organization_id,
                Contact.deleted_at.is_(None),
            )
        ).all()
    )
    seniorities = [c.seniority for c in contacts if c.seniority]

    return AccountScoringInput(
        name=account.name,
        domain=account.domain,
        normalized_domain=account.normalized_domain,
        industry=account.industry,
        employee_count=account.employee_count,
        employee_range=account.employee_range,
        hq_country=account.hq_country,
        technologies=technologies,
        has_hiring_signal=has_hiring,
        has_funding_or_expansion_signal=has_funding_or_exp,
        contact_seniorities=seniorities,
    )


def evaluate_and_persist_account_score(
    db: Session,
    organization_id: uuid.UUID,
    account: Account,
    profile: IcpProfile,
) -> LeadScore:
    """Evaluate an account against an ICP profile and persist LeadScore history."""
    rules = list(
        db.scalars(
            select(ScoringRule).where(
                ScoringRule.organization_id == organization_id,
                ScoringRule.icp_profile_id == profile.id,
            )
        ).all()
    )
    rule_dicts: list[dict[str, Any]] = [
        {
            "id": str(r.id),
            "name": r.name,
            "rule_type": r.rule_type,
            "weight": r.weight,
            "is_enabled": r.is_enabled,
            "config_json": r.config_json,
        }
        for r in rules
    ]

    scoring_input = build_account_scoring_input(db, organization_id, account)
    result = evaluate_account_deterministically(scoring_input, rule_dicts)

    now = datetime.now(UTC)
    breakdown = {
        "category": result.category,
        "qualifies": result.qualifies,
        "raw_points": result.raw_points,
        "max_possible_points": result.max_possible_points,
        "contributions": [
            {
                "rule_id": c.rule_id,
                "rule_name": c.rule_name,
                "rule_type": c.rule_type,
                "enabled": c.enabled,
                "matched": c.matched,
                "weight": c.weight,
                "points_awarded": c.points_awarded,
                "reason": c.reason,
            }
            for c in result.contributions
        ],
    }

    lead_score = LeadScore(
        organization_id=organization_id,
        account_id=account.id,
        icp_profile_id=profile.id,
        score=result.score,
        tier=result.tier,
        breakdown_json=breakdown,
        calculated_at=now,
    )
    db.add(lead_score)

    account.icp_score = result.score
    account.icp_tier = result.tier
    account.qualification_status = "qualified" if result.qualifies else "unqualified"

    record_activity_event(
        db,
        organization_id=organization_id,
        event_type="icp_scoring",
        title="ICP score calculated",
        description=f"Scored {account.name}: {result.score}/100 ({result.category}).",
        status="success" if result.qualifies else "info",
        actor_type="system",
        account_id=account.id,
        metadata={
            "account_name": account.name,
            "score": result.score,
            "tier": result.tier,
            "category": result.category,
        },
    )

    db.commit()
    db.refresh(lead_score)
    return lead_score


def recalculate_account_if_active_profile(
    db: Session,
    organization_id: uuid.UUID,
    account_id: uuid.UUID,
) -> LeadScore | None:
    """Recalculate an account's score when relevant data changes if an active ICP profile exists."""
    profile = db.scalar(
        select(IcpProfile)
        .where(
            IcpProfile.organization_id == organization_id,
            IcpProfile.is_active.is_(True),
            IcpProfile.deleted_at.is_(None),
        )
        .order_by(desc(IcpProfile.updated_at))
    )
    if profile is None:
        return None
    account = db.scalar(
        select(Account).where(
            Account.id == account_id,
            Account.organization_id == organization_id,
            Account.deleted_at.is_(None),
        )
    )
    if account is None:
        return None
    return evaluate_and_persist_account_score(db, organization_id, account, profile)


def resolve_profile_for_org(
    db: Session,
    organization_id: uuid.UUID,
    profile_id: uuid.UUID | None = None,
) -> IcpProfile:
    if profile_id is not None:
        profile = db.scalar(
            select(IcpProfile).where(
                IcpProfile.id == profile_id,
                IcpProfile.organization_id == organization_id,
                IcpProfile.deleted_at.is_(None),
            )
        )
    else:
        profile = db.scalar(
            select(IcpProfile)
            .where(
                IcpProfile.organization_id == organization_id,
                IcpProfile.is_active.is_(True),
                IcpProfile.deleted_at.is_(None),
            )
            .order_by(desc(IcpProfile.updated_at))
        )
    if profile is None:
        raise AppError(
            code="ICP_PROFILE_NOT_FOUND",
            message="No active ICP profile found for organization.",
            status_code=404,
        )
    return profile
