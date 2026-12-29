import math
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.database.models import Account, AccountContact, Contact
from app.database.session import get_db
from app.modules.accounts.schemas import SortOrder
from app.modules.auth.context import AuthContext
from app.modules.auth.dependencies import (
    get_auth_context,
    require_permission,
    require_writable_org,
)
from app.modules.auth.permissions import Permission
from app.modules.contacts.schemas import (
    AssociateAccountRequest,
    ContactCreate,
    ContactResponse,
    ContactSortField,
    ContactUpdate,
    PaginatedContactsResponse,
)

router = APIRouter(prefix="/contacts", tags=["contacts"])


def _resolve_primary_account(db: Session, contact_id: uuid.UUID) -> tuple[str | None, str | None]:
    row = db.execute(
        select(Account.id, Account.name)
        .join(AccountContact, AccountContact.account_id == Account.id)
        .where(
            AccountContact.contact_id == contact_id,
            Account.deleted_at.is_(None),
        )
        .order_by(AccountContact.is_primary.desc(), AccountContact.created_at.asc())
    ).first()
    if row is None:
        return None, None
    return str(row[0]), row[1]


def _to_response(db: Session, c: Contact) -> ContactResponse:
    account_id, account_name = _resolve_primary_account(db, c.id)
    return ContactResponse(
        id=str(c.id),
        organization_id=str(c.organization_id),
        first_name=c.first_name,
        last_name=c.last_name,
        email=c.email,
        normalized_email=c.normalized_email,
        title=c.title,
        department=c.department,
        seniority=c.seniority,
        phone=c.phone,
        linkedin_url=c.linkedin_url,
        contact_status=c.contact_status,
        account_id=account_id,
        account_name=account_name,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


@router.post("", response_model=ContactResponse, status_code=status.HTTP_201_CREATED)
def create_contact(
    payload: ContactCreate,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.IMPORTS_CREATE)),
    db: Session = Depends(get_db),
) -> ContactResponse:
    """Create a validated contact and optionally link it to an organization account."""
    if payload.account_id is not None:
        acc = db.scalar(
            select(Account).where(
                Account.id == payload.account_id,
                Account.organization_id == ctx.organization.id,
                Account.deleted_at.is_(None),
            )
        )
        if acc is None:
            raise AppError(
                code="ACCOUNT_NOT_FOUND",
                message="Associated account not found in organization.",
                status_code=404,
            )

    contact = Contact(
        organization_id=ctx.organization.id,
        first_name=payload.first_name,
        last_name=payload.last_name,
        email=payload.email,
        normalized_email=payload.email,
        title=payload.title,
        department=payload.department,
        seniority=payload.seniority,
        phone=payload.phone,
        linkedin_url=payload.linkedin_url,
        contact_status=payload.contact_status,
    )
    db.add(contact)
    try:
        db.flush()
        if payload.account_id is not None:
            db.add(
                AccountContact(
                    organization_id=ctx.organization.id,
                    account_id=payload.account_id,
                    contact_id=contact.id,
                    is_primary=payload.is_primary,
                )
            )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            code="DUPLICATE_CONTACT_EMAIL",
            message=f"An active contact with email '{payload.email}' already exists.",
            status_code=409,
        ) from exc

    db.refresh(contact)
    return _to_response(db, contact)


@router.get("", response_model=PaginatedContactsResponse)
def list_contacts(
    search: str | None = Query(default=None),
    seniority: str | None = Query(default=None),
    department: str | None = Query(default=None),
    contact_status: str | None = Query(default=None),
    sort_by: ContactSortField = Query(default="created_at"),
    sort_order: SortOrder = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> PaginatedContactsResponse:
    """List tenant-scoped contacts with search, seniority/department filters, and pagination."""
    filters = [
        Contact.organization_id == ctx.organization.id,
        Contact.deleted_at.is_(None),
    ]
    if search:
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                Contact.first_name.ilike(term),
                Contact.last_name.ilike(term),
                Contact.normalized_email.ilike(term),
                Contact.title.ilike(term),
            )
        )
    if seniority:
        filters.append(Contact.seniority == seniority)
    if department:
        filters.append(Contact.department == department)
    if contact_status:
        filters.append(Contact.contact_status == contact_status)

    total = db.scalar(select(func.count()).select_from(Contact).where(*filters)) or 0
    sort_col = getattr(Contact, sort_by)
    order_expr = asc(sort_col) if sort_order == "asc" else desc(sort_col)

    items = list(
        db.scalars(
            select(Contact)
            .where(*filters)
            .order_by(order_expr)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    total_pages = max(1, math.ceil(total / page_size))

    return PaginatedContactsResponse(
        items=[_to_response(db, c) for c in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/{contact_id}", response_model=ContactResponse)
def get_contact(
    contact_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ContactResponse:
    """Get contact details strictly scoped to the verified organization."""
    c = db.scalar(
        select(Contact).where(
            Contact.id == contact_id,
            Contact.organization_id == ctx.organization.id,
            Contact.deleted_at.is_(None),
        )
    )
    if c is None:
        raise AppError(code="CONTACT_NOT_FOUND", message="Contact not found.", status_code=404)
    return _to_response(db, c)


@router.patch("/{contact_id}", response_model=ContactResponse)
def update_contact(
    contact_id: uuid.UUID,
    payload: ContactUpdate,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ACCOUNTS_ENRICH)),
    db: Session = Depends(get_db),
) -> ContactResponse:
    """Update contact fields with email/phone normalization and duplicate protection."""
    c = db.scalar(
        select(Contact).where(
            Contact.id == contact_id,
            Contact.organization_id == ctx.organization.id,
            Contact.deleted_at.is_(None),
        )
    )
    if c is None:
        raise AppError(code="CONTACT_NOT_FOUND", message="Contact not found.", status_code=404)

    data = payload.model_dump(exclude_unset=True)
    for field in (
        "first_name",
        "last_name",
        "title",
        "department",
        "seniority",
        "phone",
        "linkedin_url",
        "contact_status",
    ):
        if field in data:
            setattr(c, field, data[field])
    if "email" in data:
        c.email = data["email"]
        c.normalized_email = data["email"]

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            code="DUPLICATE_CONTACT_EMAIL",
            message=f"An active contact with email '{c.normalized_email}' already exists.",
            status_code=409,
        ) from exc

    db.refresh(c)
    return _to_response(db, c)


@router.delete("/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_contact(
    contact_id: uuid.UUID,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ACCOUNTS_ENRICH)),
    db: Session = Depends(get_db),
) -> None:
    """Soft-delete (archive) a contact within the verified organization."""
    c = db.scalar(
        select(Contact).where(
            Contact.id == contact_id,
            Contact.organization_id == ctx.organization.id,
            Contact.deleted_at.is_(None),
        )
    )
    if c is None:
        raise AppError(code="CONTACT_NOT_FOUND", message="Contact not found.", status_code=404)
    c.deleted_at = datetime.now(UTC)
    db.commit()


@router.post("/{contact_id}/accounts", response_model=ContactResponse)
def associate_contact_with_account(
    contact_id: uuid.UUID,
    payload: AssociateAccountRequest,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ACCOUNTS_ENRICH)),
    db: Session = Depends(get_db),
) -> ContactResponse:
    """Associate a contact with an account inside the same organization."""
    c = db.scalar(
        select(Contact).where(
            Contact.id == contact_id,
            Contact.organization_id == ctx.organization.id,
            Contact.deleted_at.is_(None),
        )
    )
    if c is None:
        raise AppError(code="CONTACT_NOT_FOUND", message="Contact not found.", status_code=404)

    acc = db.scalar(
        select(Account).where(
            Account.id == payload.account_id,
            Account.organization_id == ctx.organization.id,
            Account.deleted_at.is_(None),
        )
    )
    if acc is None:
        raise AppError(code="ACCOUNT_NOT_FOUND", message="Account not found.", status_code=404)

    link = AccountContact(
        organization_id=ctx.organization.id,
        account_id=acc.id,
        contact_id=c.id,
        is_primary=payload.is_primary,
        role_label=payload.role_label,
    )
    db.add(link)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            code="ALREADY_ASSOCIATED",
            message="Contact is already associated with this account.",
            status_code=409,
        ) from exc

    return _to_response(db, c)
