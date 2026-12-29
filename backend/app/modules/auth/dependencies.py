import uuid
from collections.abc import Callable

from fastapi import Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import organization_id_ctx
from app.core.rls import set_rls_organization_id
from app.database.models import Organization, OrganizationMembership, UserProfile
from app.database.session import get_db
from app.modules.auth.clerk import ClerkClaims, ClerkTokenVerifier
from app.modules.auth.context import AuthContext
from app.modules.auth.permissions import Permission, Role, has_permission, map_clerk_role


def get_token_verifier() -> ClerkTokenVerifier:
    """Dependency returning the server-side Clerk JWT verifier."""
    return ClerkTokenVerifier.from_settings(get_settings())


def _extract_bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise AppError(
            code="INVALID_AUTH_HEADER",
            message="Authorization header must use Bearer token format.",
            status_code=401,
        )
    return parts[1].strip()


def _upsert_user_profile(db: Session, claims: ClerkClaims) -> UserProfile:
    user = db.scalar(select(UserProfile).where(UserProfile.clerk_user_id == claims.sub))
    if user is None:
        user = UserProfile(
            clerk_user_id=claims.sub,
            email=claims.email,
            full_name=claims.full_name,
        )
        db.add(user)
        db.flush()
    else:
        changed = False
        if (
            claims.email
            and user.email != claims.email
            and not claims.email.endswith("@clerk.local")
        ):
            user.email = claims.email
            changed = True
        if claims.full_name and user.full_name != claims.full_name:
            user.full_name = claims.full_name
            changed = True
        if changed:
            db.flush()
    return user


def get_authenticated_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
    verifier: ClerkTokenVerifier = Depends(get_token_verifier),
) -> tuple[UserProfile, ClerkClaims]:
    """Verify Clerk JWT and return internal UserProfile + verified claims."""
    token = _extract_bearer_token(authorization)
    if not token:
        raise AppError(
            code="AUTHENTICATION_REQUIRED",
            message="Authentication credentials were not provided.",
            status_code=401,
        )
    claims = verifier.verify(token)
    user = _upsert_user_profile(db, claims)
    db.commit()
    return user, claims


def _resolve_demo_context(db: Session) -> AuthContext:
    demo_org = db.scalar(
        select(Organization).where(
            Organization.is_demo.is_(True),
            Organization.deleted_at.is_(None),
        )
    )
    if demo_org is None:
        raise AppError(
            code="DEMO_WORKSPACE_UNAVAILABLE",
            message="Isolated public demo workspace is not initialized.",
            status_code=404,
        )
    organization_id_ctx.set(str(demo_org.id))
    set_rls_organization_id(db, demo_org.id)
    return AuthContext(
        user_profile=None,
        organization=demo_org,
        membership=None,
        role=Role.SALES_REP,
        is_demo=True,
    )


def get_auth_context(
    request: Request,
    authorization: str | None = Header(default=None),
    x_demo_mode: str | None = Header(default=None),
    x_organization_id: str | None = Header(default=None),
    db: Session = Depends(get_db),
    verifier: ClerkTokenVerifier = Depends(get_token_verifier),
) -> AuthContext:
    """Resolve verified tenant & role context, or isolated read-only demo context."""
    token = _extract_bearer_token(authorization)

    if token is None:
        if (x_demo_mode or "").lower() == "true":
            return _resolve_demo_context(db)
        raise AppError(
            code="AUTHENTICATION_REQUIRED",
            message="Provide a valid Clerk Bearer token or X-Demo-Mode: true.",
            status_code=401,
        )

    claims = verifier.verify(token)
    user = _upsert_user_profile(db, claims)

    membership: OrganizationMembership | None = None
    org: Organization | None = None

    # Never trust client-supplied X-Organization-Id without verifying membership!
    if x_organization_id:
        try:
            requested_org_uuid = uuid.UUID(x_organization_id)
        except ValueError as exc:
            raise AppError(
                code="INVALID_ORGANIZATION_ID",
                message="X-Organization-Id must be a valid UUID.",
                status_code=400,
            ) from exc

        stmt = (
            select(OrganizationMembership, Organization)
            .join(Organization, Organization.id == OrganizationMembership.organization_id)
            .where(
                OrganizationMembership.user_profile_id == user.id,
                OrganizationMembership.organization_id == requested_org_uuid,
                Organization.deleted_at.is_(None),
                Organization.is_demo.is_(False),
            )
        )
        row = db.execute(stmt).first()
        if row is None:
            raise AppError(
                code="FORBIDDEN_TENANT",
                message="You do not have membership in the requested organization.",
                status_code=403,
            )
        membership, org = row
    elif claims.org_id:
        stmt = (
            select(OrganizationMembership, Organization)
            .join(Organization, Organization.id == OrganizationMembership.organization_id)
            .where(
                OrganizationMembership.user_profile_id == user.id,
                Organization.clerk_org_id == claims.org_id,
                Organization.deleted_at.is_(None),
                Organization.is_demo.is_(False),
            )
        )
        row = db.execute(stmt).first()
        if row is None:
            raise AppError(
                code="MEMBERSHIP_NOT_FOUND",
                message="No active organization membership found for Clerk org.",
                status_code=403,
            )
        membership, org = row
    else:
        stmt = (
            select(OrganizationMembership, Organization)
            .join(Organization, Organization.id == OrganizationMembership.organization_id)
            .where(
                OrganizationMembership.user_profile_id == user.id,
                Organization.deleted_at.is_(None),
                Organization.is_demo.is_(False),
            )
            .order_by(OrganizationMembership.created_at.asc())
        )
        row = db.execute(stmt).first()
        if row is None:
            raise AppError(
                code="NO_ORGANIZATION",
                message="User does not belong to any organization yet.",
                status_code=403,
            )
        membership, org = row

    role = (
        Role(membership.role)
        if membership.role in Role._value2member_map_
        else map_clerk_role(claims.org_role)
    )
    db.commit()

    organization_id_ctx.set(str(org.id))
    set_rls_organization_id(db, org.id)

    return AuthContext(
        user_profile=user,
        organization=org,
        membership=membership,
        role=role,
        is_demo=False,
    )


def require_writable_org(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
    """Block all mutating operations when in read-only public demo mode."""
    if ctx.is_demo or ctx.organization.is_demo:
        raise AppError(
            code="DEMO_READ_ONLY",
            message="Public demo mode is read-only. Sign up via Clerk to modify records.",
            status_code=403,
        )
    return ctx


def require_permission(permission: Permission) -> Callable[[AuthContext], AuthContext]:
    """Dependency factory enforcing RBAC permission checks."""

    def _checker(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if not has_permission(ctx.role, permission):
            raise AppError(
                code="INSUFFICIENT_PERMISSIONS",
                message=f"Role '{ctx.role}' lacks required permission '{permission}'.",
                status_code=403,
            )
        return ctx

    return _checker
