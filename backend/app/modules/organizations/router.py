import re
import uuid

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.database.models import Organization, OrganizationMembership, UserProfile
from app.database.session import get_db
from app.modules.audit.service import record_audit_log
from app.modules.auth.clerk import ClerkClaims
from app.modules.auth.context import AuthContext
from app.modules.auth.dependencies import (
    get_auth_context,
    get_authenticated_user,
    require_permission,
    require_writable_org,
)
from app.modules.auth.permissions import Permission, Role

router = APIRouter(prefix="/organizations", tags=["organizations"])


class CreateOrganizationRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    slug: str | None = Field(default=None, min_length=2, max_length=128)
    clerk_org_id: str | None = Field(default=None, max_length=128)


class UpdateOrganizationRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)


class OrganizationResponse(BaseModel):
    id: str
    name: str
    slug: str
    is_demo: bool


class InviteMemberRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    full_name: str | None = Field(default=None, max_length=255)
    role: Role = Role.SALES_REP


class UpdateMemberRoleRequest(BaseModel):
    role: Role


class MemberResponse(BaseModel):
    membership_id: str
    user_id: str
    email: str
    full_name: str | None
    role: str


def _slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return cleaned or f"org-{uuid.uuid4().hex[:6]}"


@router.post("", response_model=OrganizationResponse, status_code=status.HTTP_201_CREATED)
def create_organization(
    payload: CreateOrganizationRequest,
    auth: tuple[UserProfile, ClerkClaims] = Depends(get_authenticated_user),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    """Create a new organization and assign the creator as Administrator."""
    user, claims = auth
    slug = _slugify(payload.slug or payload.name)

    existing = db.scalar(select(Organization).where(Organization.slug == slug))
    if existing is not None:
        slug = f"{slug}-{uuid.uuid4().hex[:4]}"

    org = Organization(
        name=payload.name,
        slug=slug,
        clerk_org_id=payload.clerk_org_id or claims.org_id,
        is_demo=False,
    )
    db.add(org)
    db.flush()

    membership = OrganizationMembership(
        organization_id=org.id,
        user_profile_id=user.id,
        role=Role.ADMIN.value,
    )
    db.add(membership)
    db.commit()

    return OrganizationResponse(
        id=str(org.id),
        name=org.name,
        slug=org.slug,
        is_demo=org.is_demo,
    )


@router.get("/current", response_model=OrganizationResponse)
def get_current_organization(
    ctx: AuthContext = Depends(get_auth_context),
) -> OrganizationResponse:
    """Return the active organization resolved from auth context."""
    return OrganizationResponse(
        id=str(ctx.organization.id),
        name=ctx.organization.name,
        slug=ctx.organization.slug,
        is_demo=ctx.organization.is_demo,
    )


@router.patch("/current", response_model=OrganizationResponse)
def update_current_organization(
    payload: UpdateOrganizationRequest,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.ORG_MANAGE)),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    """Update current organization details (Administrator only)."""
    org = db.scalar(select(Organization).where(Organization.id == ctx.organization.id))
    if org is None:
        raise AppError(code="ORG_NOT_FOUND", message="Organization not found.", status_code=404)
    org.name = payload.name
    db.commit()
    return OrganizationResponse(
        id=str(org.id),
        name=org.name,
        slug=org.slug,
        is_demo=org.is_demo,
    )


@router.get("/current/members", response_model=list[MemberResponse])
def list_organization_members(
    ctx: AuthContext = Depends(get_auth_context),
    _perm: AuthContext = Depends(require_permission(Permission.MEMBERS_MANAGE)),
    db: Session = Depends(get_db),
) -> list[MemberResponse]:
    """List members of the active organization (Administrator only)."""
    rows = db.execute(
        select(OrganizationMembership, UserProfile)
        .join(UserProfile, UserProfile.id == OrganizationMembership.user_profile_id)
        .where(OrganizationMembership.organization_id == ctx.organization.id)
    ).all()
    return [
        MemberResponse(
            membership_id=str(m.id),
            user_id=str(u.id),
            email=u.email,
            full_name=u.full_name,
            role=m.role,
        )
        for m, u in rows
    ]


@router.post(
    "/current/invitations",
    response_model=MemberResponse,
    status_code=status.HTTP_201_CREATED,
)
def invite_member(
    payload: InviteMemberRequest,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.MEMBERS_MANAGE)),
    db: Session = Depends(get_db),
) -> MemberResponse:
    """Invite a user to the current organization with a role (Administrator only)."""
    normalized_email = payload.email.strip().lower()
    user = db.scalar(select(UserProfile).where(UserProfile.email == normalized_email))
    if user is None:
        user = UserProfile(
            clerk_user_id=f"invited_{uuid.uuid4().hex[:16]}",
            email=normalized_email,
            full_name=payload.full_name,
        )
        db.add(user)
        db.flush()

    existing_membership = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == ctx.organization.id,
            OrganizationMembership.user_profile_id == user.id,
        )
    )
    if existing_membership is not None:
        raise AppError(
            code="ALREADY_MEMBER",
            message="User is already a member of this organization.",
            status_code=409,
        )

    membership = OrganizationMembership(
        organization_id=ctx.organization.id,
        user_profile_id=user.id,
        role=payload.role.value,
    )
    db.add(membership)
    db.commit()

    return MemberResponse(
        membership_id=str(membership.id),
        user_id=str(user.id),
        email=user.email,
        full_name=user.full_name,
        role=membership.role,
    )


@router.patch("/current/members/{membership_id}", response_model=MemberResponse)
def update_member_role(
    membership_id: uuid.UUID,
    payload: UpdateMemberRoleRequest,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.MEMBERS_MANAGE)),
    db: Session = Depends(get_db),
) -> MemberResponse:
    """Update a member's role within the current organization (Administrator only)."""
    row = db.execute(
        select(OrganizationMembership, UserProfile)
        .join(UserProfile, UserProfile.id == OrganizationMembership.user_profile_id)
        .where(
            OrganizationMembership.id == membership_id,
            OrganizationMembership.organization_id == ctx.organization.id,
        )
    ).first()
    if row is None:
        raise AppError(code="MEMBER_NOT_FOUND", message="Membership not found.", status_code=404)

    membership, user = row
    old_role = membership.role
    membership.role = payload.role.value
    record_audit_log(
        db,
        organization_id=ctx.organization.id,
        action="member.role_updated",
        resource_type="organization_membership",
        resource_id=membership.id,
        actor_user_id=ctx.user_profile.id if ctx.user_profile else None,
        metadata={"old_role": old_role, "new_role": membership.role, "email": user.email},
    )
    db.commit()

    return MemberResponse(
        membership_id=str(membership.id),
        user_id=str(user.id),
        email=user.email,
        full_name=user.full_name,
        role=membership.role,
    )


@router.delete("/current/members/{membership_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(
    membership_id: uuid.UUID,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.MEMBERS_MANAGE)),
    db: Session = Depends(get_db),
) -> None:
    """Remove a member from the current organization (Administrator only)."""
    membership = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.id == membership_id,
            OrganizationMembership.organization_id == ctx.organization.id,
        )
    )
    if membership is None:
        raise AppError(code="MEMBER_NOT_FOUND", message="Membership not found.", status_code=404)
    db.delete(membership)
    db.commit()
