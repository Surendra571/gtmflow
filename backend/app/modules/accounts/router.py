import math
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.database.models import Account
from app.database.session import get_db
from app.modules.accounts.schemas import (
    AccountCreate,
    AccountResponse,
    AccountSortField,
    AccountUpdate,
    PaginatedAccountsResponse,
    SortOrder,
)
from app.modules.audit.service import record_audit_log
from app.modules.auth.context import AuthContext
from app.modules.auth.dependencies import (
    get_auth_context,
    require_permission,
    require_writable_org,
)
from app.modules.auth.permissions import Permission
from app.modules.normalization.utils import normalize_company_name, normalize_domain

router = APIRouter(prefix="/accounts", tags=["accounts"])


def _to_response(acc: Account) -> AccountResponse:
    return AccountResponse(
        id=str(acc.id),
        organization_id=str(acc.organization_id),
        name=acc.name,
        normalized_name=acc.normalized_name,
        domain=acc.domain,
        normalized_domain=acc.normalized_domain,
        website_url=acc.website_url,
        industry=acc.industry,
        employee_count=acc.employee_count,
        employee_range=acc.employee_range,
        hq_country=acc.hq_country,
        hq_city=acc.hq_city,
        description=acc.description,
        qualification_status=acc.qualification_status,
        enrichment_status=acc.enrichment_status,
        last_enriched_at=acc.last_enriched_at,
        icp_score=acc.icp_score,
        icp_tier=acc.icp_tier,
        approval_status=acc.approval_status,
        sync_status=acc.sync_status,
        created_at=acc.created_at,
        updated_at=acc.updated_at,
    )


def _derive_employee_range(count: int | None) -> str | None:
    if count is None:
        return None
    if count < 50:
        return "1-49"
    if count <= 250:
        return "50-250"
    if count <= 500:
        return "251-500"
    return "501+"


@router.post("", response_model=AccountResponse, status_code=status.HTTP_201_CREATED)
def create_account(
    payload: AccountCreate,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.IMPORTS_CREATE)),
    db: Session = Depends(get_db),
) -> AccountResponse:
    """Create a normalized account scoped to the authenticated organization."""
    norm_domain = payload.domain
    norm_name = normalize_company_name(payload.name)
    emp_range = payload.employee_range or _derive_employee_range(payload.employee_count)
    metadata = {"assigned_user_id": payload.assigned_user_id} if payload.assigned_user_id else None

    acc = Account(
        organization_id=ctx.organization.id,
        name=payload.name.strip(),
        normalized_name=norm_name,
        domain=norm_domain,
        normalized_domain=norm_domain,
        website_url=payload.website_url,
        industry=payload.industry,
        employee_count=payload.employee_count,
        employee_range=emp_range,
        hq_country=payload.hq_country,
        hq_city=payload.hq_city,
        description=payload.description,
        icp_score=payload.icp_score,
        icp_tier=payload.icp_tier,
        qualification_status=payload.qualification_status,
        metadata_json=metadata,
    )
    db.add(acc)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            code="DUPLICATE_ACCOUNT_DOMAIN",
            message=f"An active account with domain '{norm_domain}' already exists.",
            status_code=409,
        ) from exc
    db.refresh(acc)
    record_audit_log(
        db,
        organization_id=ctx.organization.id,
        action="account.created",
        resource_type="account",
        resource_id=acc.id,
        actor_user_id=ctx.user_profile.id if ctx.user_profile else None,
        metadata={"name": acc.name, "domain": acc.normalized_domain},
    )
    db.commit()

    from app.modules.scoring.service import recalculate_account_if_active_profile

    recalculate_account_if_active_profile(db, ctx.organization.id, acc.id)
    db.refresh(acc)
    return _to_response(acc)


@router.get("", response_model=PaginatedAccountsResponse)
def list_accounts(
    search: str | None = Query(default=None),
    industry: str | None = Query(default=None),
    country: str | None = Query(default=None),
    employee_range: str | None = Query(default=None),
    min_icp_score: int | None = Query(default=None, ge=0, le=100),
    max_icp_score: int | None = Query(default=None, ge=0, le=100),
    qualification_status: str | None = Query(default=None),
    sort_by: AccountSortField = Query(default="created_at"),
    sort_order: SortOrder = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> PaginatedAccountsResponse:
    """List tenant-scoped accounts with search, filtering, sorting, and pagination."""
    filters = [
        Account.organization_id == ctx.organization.id,
        Account.deleted_at.is_(None),
    ]
    if search:
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                Account.name.ilike(term),
                Account.normalized_domain.ilike(term),
                Account.industry.ilike(term),
            )
        )
    if industry:
        filters.append(Account.industry == industry)
    if country:
        filters.append(Account.hq_country == country)
    if employee_range:
        filters.append(Account.employee_range == employee_range)
    if min_icp_score is not None:
        filters.append(Account.icp_score >= min_icp_score)
    if max_icp_score is not None:
        filters.append(Account.icp_score <= max_icp_score)
    if qualification_status:
        filters.append(Account.qualification_status == qualification_status)

    sort_col = getattr(Account, sort_by)
    order_expr = asc(sort_col) if sort_order == "asc" else desc(sort_col)

    stmt = select(Account).where(*filters).order_by(order_expr)

    if not ctx.can(Permission.ACCOUNTS_READ_ALL) and ctx.user_profile is not None:
        uid = str(ctx.user_profile.id)
        all_rows = [
            acc
            for acc in db.scalars(stmt).all()
            if (acc.metadata_json or {}).get("assigned_user_id") == uid
        ]
        total = len(all_rows)
        offset = (page - 1) * page_size
        items = all_rows[offset : offset + page_size]
    else:
        total = db.scalar(select(func.count()).select_from(Account).where(*filters)) or 0
        items = list(db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all())

    total_pages = max(1, math.ceil(total / page_size))
    return PaginatedAccountsResponse(
        items=[_to_response(acc) for acc in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/{account_id}", response_model=AccountResponse)
def get_account(
    account_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> AccountResponse:
    """Get account details strictly scoped to the verified organization."""
    acc = db.scalar(
        select(Account).where(
            Account.id == account_id,
            Account.organization_id == ctx.organization.id,
            Account.deleted_at.is_(None),
        )
    )
    if acc is None:
        raise AppError(code="ACCOUNT_NOT_FOUND", message="Account not found.", status_code=404)

    if (
        not ctx.can(Permission.ACCOUNTS_READ_ALL)
        and ctx.user_profile is not None
        and (acc.metadata_json or {}).get("assigned_user_id") != str(ctx.user_profile.id)
    ):
        raise AppError(
            code="INSUFFICIENT_PERMISSIONS",
            message="Sales Representatives can only view assigned accounts.",
            status_code=403,
        )

    return _to_response(acc)


@router.patch("/{account_id}", response_model=AccountResponse)
def update_account(
    account_id: uuid.UUID,
    payload: AccountUpdate,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ACCOUNTS_ENRICH)),
    db: Session = Depends(get_db),
) -> AccountResponse:
    """Update account fields with re-normalization and duplicate protection."""
    acc = db.scalar(
        select(Account).where(
            Account.id == account_id,
            Account.organization_id == ctx.organization.id,
            Account.deleted_at.is_(None),
        )
    )
    if acc is None:
        raise AppError(code="ACCOUNT_NOT_FOUND", message="Account not found.", status_code=404)

    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is not None:
        acc.name = data["name"].strip()
        acc.normalized_name = normalize_company_name(acc.name)
    if "domain" in data:
        acc.domain = data["domain"]
        acc.normalized_domain = data["domain"]
    if "website_url" in data:
        acc.website_url = data["website_url"]
    if "industry" in data:
        acc.industry = data["industry"]
    if "employee_count" in data:
        acc.employee_count = data["employee_count"]
        if "employee_range" not in data:
            acc.employee_range = _derive_employee_range(data["employee_count"])
    if "employee_range" in data:
        acc.employee_range = data["employee_range"]
    if "hq_country" in data:
        acc.hq_country = data["hq_country"]
    if "hq_city" in data:
        acc.hq_city = data["hq_city"]
    if "description" in data:
        acc.description = data["description"]
    if "qualification_status" in data and data["qualification_status"] is not None:
        acc.qualification_status = data["qualification_status"]

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            code="DUPLICATE_ACCOUNT_DOMAIN",
            message=f"An active account with domain '{acc.normalized_domain}' already exists.",
            status_code=409,
        ) from exc
    db.refresh(acc)
    record_audit_log(
        db,
        organization_id=ctx.organization.id,
        action="account.updated",
        resource_type="account",
        resource_id=acc.id,
        actor_user_id=ctx.user_profile.id if ctx.user_profile else None,
        metadata={"name": acc.name, "domain": acc.normalized_domain},
    )
    db.commit()

    from app.modules.scoring.service import recalculate_account_if_active_profile

    recalculate_account_if_active_profile(db, ctx.organization.id, acc.id)
    db.refresh(acc)
    return _to_response(acc)


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_account(
    account_id: uuid.UUID,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ACCOUNTS_ENRICH)),
    db: Session = Depends(get_db),
) -> None:
    """Soft-delete (archive) an account within the verified organization."""
    acc = db.scalar(
        select(Account).where(
            Account.id == account_id,
            Account.organization_id == ctx.organization.id,
            Account.deleted_at.is_(None),
        )
    )
    if acc is None:
        raise AppError(code="ACCOUNT_NOT_FOUND", message="Account not found.", status_code=404)
    acc.deleted_at = datetime.now(UTC)
    record_audit_log(
        db,
        organization_id=ctx.organization.id,
        action="account.archived",
        resource_type="account",
        resource_id=acc.id,
        actor_user_id=ctx.user_profile.id if ctx.user_profile else None,
        metadata={"name": acc.name},
    )
    db.commit()


class LegacyImportAccountRequest(BaseModel):
    name: str
    domain: str | None = None
    assigned_user_id: str | None = None


@router.post("/import", response_model=AccountResponse, status_code=status.HTTP_201_CREATED)
def import_account(
    payload: LegacyImportAccountRequest,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.IMPORTS_CREATE)),
    db: Session = Depends(get_db),
) -> AccountResponse:
    """Import an account (Administrator or GTM Operations Manager; blocked in demo mode)."""
    norm_domain = normalize_domain(payload.domain) if payload.domain else None
    metadata = {"assigned_user_id": payload.assigned_user_id} if payload.assigned_user_id else None
    acc = Account(
        organization_id=ctx.organization.id,
        name=payload.name.strip(),
        normalized_name=normalize_company_name(payload.name),
        domain=norm_domain,
        normalized_domain=norm_domain,
        metadata_json=metadata,
    )
    db.add(acc)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            code="DUPLICATE_ACCOUNT_DOMAIN",
            message=f"An active account with domain '{norm_domain}' already exists.",
            status_code=409,
        ) from exc
    db.refresh(acc)
    record_audit_log(
        db,
        organization_id=ctx.organization.id,
        action="account.created",
        resource_type="account",
        resource_id=acc.id,
        actor_user_id=ctx.user_profile.id if ctx.user_profile else None,
        metadata={"name": acc.name, "domain": acc.normalized_domain},
    )
    db.commit()

    from app.modules.scoring.service import recalculate_account_if_active_profile

    recalculate_account_if_active_profile(db, ctx.organization.id, acc.id)
    db.refresh(acc)
    return _to_response(acc)


@router.post("/icp-config", status_code=status.HTTP_200_OK)
def configure_icp(
    _ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ICP_CONFIGURE)),
) -> dict[str, str]:
    """Configure ICP scoring rules (Administrator only)."""
    return {"status": "ok"}
