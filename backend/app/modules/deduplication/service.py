import uuid
from datetime import UTC, datetime
from difflib import SequenceMatcher

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.database.models import (
    Account,
    AccountContact,
    AiResearch,
    ApprovalRequest,
    BuyingSignal,
    Contact,
    DeduplicationMatch,
    LeadScore,
    MergeHistory,
)
from app.modules.audit.activity import record_activity_event
from app.modules.deduplication.schemas import (
    AccountMergeSide,
    MergeFieldPreview,
    MergePreviewResponse,
)

SAFE_EXACT_MATCH_TYPES = {"exact_domain", "exact_email"}


def _name_similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return round(SequenceMatcher(None, a, b).ratio(), 4)


def _pair_exists(
    db: Session,
    organization_id: uuid.UUID,
    acc_a_id: uuid.UUID,
    acc_b_id: uuid.UUID,
) -> bool:
    existing = db.scalar(
        select(DeduplicationMatch.id).where(
            DeduplicationMatch.organization_id == organization_id,
            or_(
                (DeduplicationMatch.source_account_id == acc_a_id)
                & (DeduplicationMatch.matched_account_id == acc_b_id),
                (DeduplicationMatch.source_account_id == acc_b_id)
                & (DeduplicationMatch.matched_account_id == acc_a_id),
            ),
        )
    )
    return existing is not None


def scan_account_duplicates(
    db: Session,
    organization_id: uuid.UUID,
    fuzzy_threshold: float = 0.82,
) -> list[DeduplicationMatch]:
    """Scan active accounts within a single organization for exact and fuzzy duplicates.

    Never scans across tenants and never silently merges uncertain records.
    """
    accounts = list(
        db.scalars(
            select(Account)
            .where(
                Account.organization_id == organization_id,
                Account.deleted_at.is_(None),
            )
            .order_by(Account.created_at.asc())
        ).all()
    )

    created_matches: list[DeduplicationMatch] = []

    # 1. Exact email match across contacts linked to different accounts
    contact_rows = db.execute(
        select(Contact.normalized_email, AccountContact.account_id)
        .join(AccountContact, AccountContact.contact_id == Contact.id)
        .join(Account, Account.id == AccountContact.account_id)
        .where(
            Contact.organization_id == organization_id,
            Contact.deleted_at.is_(None),
            Contact.normalized_email.is_not(None),
            Account.deleted_at.is_(None),
        )
    ).all()

    email_to_accounts: dict[str, list[uuid.UUID]] = {}
    for norm_email, acc_id in contact_rows:
        if norm_email:
            email_to_accounts.setdefault(norm_email, [])
            if acc_id not in email_to_accounts[norm_email]:
                email_to_accounts[norm_email].append(acc_id)

    for acc_ids in email_to_accounts.values():
        if len(acc_ids) >= 2:
            for i in range(len(acc_ids)):
                for j in range(i + 1, len(acc_ids)):
                    if not _pair_exists(db, organization_id, acc_ids[i], acc_ids[j]):
                        m = DeduplicationMatch(
                            organization_id=organization_id,
                            source_account_id=acc_ids[i],
                            matched_account_id=acc_ids[j],
                            match_type="exact_email",
                            confidence=1.0,
                            status="pending",
                        )
                        db.add(m)
                        created_matches.append(m)

    # 2. Account-to-account exact domain, normalized name, and fuzzy name matching
    for i in range(len(accounts)):
        for j in range(i + 1, len(accounts)):
            a = accounts[i]
            b = accounts[j]
            if _pair_exists(db, organization_id, a.id, b.id):
                continue

            match_type: str | None = None
            confidence = 0.0

            if (
                a.normalized_domain
                and b.normalized_domain
                and a.normalized_domain == b.normalized_domain
            ):
                match_type = "exact_domain"
                confidence = 1.0
            elif a.normalized_name and b.normalized_name:
                if a.normalized_name == b.normalized_name:
                    match_type = "normalized_name"
                    confidence = 0.90
                else:
                    sim = _name_similarity(a.normalized_name, b.normalized_name)
                    if sim >= fuzzy_threshold:
                        match_type = "fuzzy_name"
                        confidence = sim

            if match_type is not None:
                m = DeduplicationMatch(
                    organization_id=organization_id,
                    source_account_id=a.id,
                    matched_account_id=b.id,
                    match_type=match_type,
                    confidence=confidence,
                    status="pending",
                )
                db.add(m)
                created_matches.append(m)

    if created_matches:
        record_activity_event(
            db,
            organization_id=organization_id,
            event_type="duplicate_detection",
            title="Duplicate detection completed",
            description=f"Flagged {len(created_matches)} duplicate account candidate(s).",
            status="warning",
            actor_type="system",
            metadata={"match_count": len(created_matches)},
        )
        db.commit()
        for m in created_matches:
            db.refresh(m)
    return created_matches


def build_merge_preview(
    db: Session,
    organization_id: uuid.UUID,
    match: DeduplicationMatch,
    primary_account_id: uuid.UUID | None = None,
) -> MergePreviewResponse:
    """Build a non-destructive field-by-field merge preview for a candidate pair."""
    if primary_account_id and primary_account_id == match.matched_account_id:
        prim_id, sec_id = match.matched_account_id, match.source_account_id
    else:
        prim_id, sec_id = match.source_account_id, match.matched_account_id

    prim = db.scalar(
        select(Account).where(Account.id == prim_id, Account.organization_id == organization_id)
    )
    sec = db.scalar(
        select(Account).where(Account.id == sec_id, Account.organization_id == organization_id)
    )
    if prim is None or sec is None:
        raise AppError(
            code="ACCOUNT_NOT_FOUND",
            message="One or both accounts in the match no longer exist.",
            status_code=404,
        )

    prim_contacts = (
        db.scalar(
            select(func.count())
            .select_from(AccountContact)
            .where(AccountContact.account_id == prim.id)
        )
        or 0
    )
    sec_contacts = (
        db.scalar(
            select(func.count())
            .select_from(AccountContact)
            .where(AccountContact.account_id == sec.id)
        )
        or 0
    )

    fields_to_preview = [
        ("name", prim.name, sec.name),
        ("domain", prim.normalized_domain, sec.normalized_domain),
        ("industry", prim.industry, sec.industry),
        ("hq_country", prim.hq_country, sec.hq_country),
        ("website_url", prim.website_url, sec.website_url),
        (
            "employee_count",
            str(prim.employee_count) if prim.employee_count is not None else None,
            str(sec.employee_count) if sec.employee_count is not None else None,
        ),
    ]

    preview_fields = [
        MergeFieldPreview(
            field=fname,
            primary_value=p_val,
            secondary_value=s_val,
            resulting_value=p_val or s_val,
        )
        for fname, p_val, s_val in fields_to_preview
    ]

    return MergePreviewResponse(
        primary_account=AccountMergeSide(
            id=str(prim.id),
            name=prim.name,
            domain=prim.normalized_domain,
            industry=prim.industry,
            employee_count=prim.employee_count,
            hq_country=prim.hq_country,
            icp_score=prim.icp_score,
            contact_count=prim_contacts,
        ),
        secondary_account=AccountMergeSide(
            id=str(sec.id),
            name=sec.name,
            domain=sec.normalized_domain,
            industry=sec.industry,
            employee_count=sec.employee_count,
            hq_country=sec.hq_country,
            icp_score=sec.icp_score,
            contact_count=sec_contacts,
        ),
        fields=preview_fields,
        contacts_to_relink=sec_contacts,
    )


def approve_merge(
    db: Session,
    organization_id: uuid.UUID,
    match_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
    primary_account_id: uuid.UUID | None = None,
) -> MergeHistory:
    """Transaction-safe merge: preserves source record via soft-delete & records MergeHistory."""
    match = db.scalar(
        select(DeduplicationMatch).where(
            DeduplicationMatch.id == match_id,
            DeduplicationMatch.organization_id == organization_id,
        )
    )
    if match is None:
        raise AppError(
            code="MATCH_NOT_FOUND", message="Duplicate match not found.", status_code=404
        )
    if match.status != "pending":
        raise AppError(
            code="MATCH_ALREADY_RESOLVED",
            message=f"Match is already '{match.status}'.",
            status_code=409,
        )

    if primary_account_id and primary_account_id == match.matched_account_id:
        prim_id, sec_id = match.matched_account_id, match.source_account_id
    else:
        prim_id, sec_id = match.source_account_id, match.matched_account_id

    prim = db.scalar(
        select(Account).where(
            Account.id == prim_id,
            Account.organization_id == organization_id,
            Account.deleted_at.is_(None),
        )
    )
    sec = db.scalar(
        select(Account).where(
            Account.id == sec_id,
            Account.organization_id == organization_id,
            Account.deleted_at.is_(None),
        )
    )
    if prim is None or sec is None:
        raise AppError(
            code="ACCOUNT_NOT_FOUND",
            message="Target accounts must be active to merge.",
            status_code=404,
        )

    snapshot = {
        "match_id": str(match.id),
        "match_type": match.match_type,
        "confidence": match.confidence,
        "primary_before": {
            "id": str(prim.id),
            "name": prim.name,
            "domain": prim.normalized_domain,
            "industry": prim.industry,
        },
        "merged_before": {
            "id": str(sec.id),
            "name": sec.name,
            "domain": sec.normalized_domain,
            "industry": sec.industry,
        },
    }

    # Fill empty fields on primary from secondary
    for field in (
        "website_url",
        "industry",
        "employee_count",
        "employee_range",
        "hq_country",
        "hq_city",
        "description",
    ):
        if getattr(prim, field) is None and getattr(sec, field) is not None:
            setattr(prim, field, getattr(sec, field))

    # Re-link AccountContacts safely
    sec_links = list(
        db.scalars(select(AccountContact).where(AccountContact.account_id == sec.id)).all()
    )
    for link in sec_links:
        exists_on_prim = db.scalar(
            select(AccountContact.id).where(
                AccountContact.organization_id == organization_id,
                AccountContact.account_id == prim.id,
                AccountContact.contact_id == link.contact_id,
            )
        )
        if exists_on_prim is None:
            link.account_id = prim.id
        else:
            db.delete(link)

    # Re-link related intelligence records
    for model in (BuyingSignal, AiResearch, ApprovalRequest, LeadScore):
        rows = db.scalars(
            select(model).where(
                model.organization_id == organization_id,
                model.account_id == sec.id,
            )
        ).all()
        for row in rows:
            row.account_id = prim.id

    # Preserve secondary record via soft-delete
    sec.deleted_at = datetime.now(UTC)

    match.status = "merged"
    match.resolved_by_user_id = actor_user_id
    match.resolved_at = datetime.now(UTC)

    history = MergeHistory(
        organization_id=organization_id,
        primary_account_id=prim.id,
        merged_account_id=sec.id,
        merged_by_user_id=actor_user_id,
        merge_snapshot_json=snapshot,
    )
    db.add(history)
    db.commit()
    db.refresh(history)
    return history


def reject_match(
    db: Session,
    organization_id: uuid.UUID,
    match_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
) -> DeduplicationMatch:
    """Dismiss a duplicate candidate match without modifying accounts."""
    match = db.scalar(
        select(DeduplicationMatch).where(
            DeduplicationMatch.id == match_id,
            DeduplicationMatch.organization_id == organization_id,
        )
    )
    if match is None:
        raise AppError(
            code="MATCH_NOT_FOUND", message="Duplicate match not found.", status_code=404
        )
    if match.status != "pending":
        raise AppError(
            code="MATCH_ALREADY_RESOLVED",
            message=f"Match is already '{match.status}'.",
            status_code=409,
        )

    match.status = "dismissed"
    match.resolved_by_user_id = actor_user_id
    match.resolved_at = datetime.now(UTC)
    db.commit()
    db.refresh(match)
    return match
