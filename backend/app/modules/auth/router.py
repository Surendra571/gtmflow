from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.modules.auth.context import AuthContext
from app.modules.auth.dependencies import get_auth_context
from app.modules.auth.permissions import ROLE_PERMISSIONS

router = APIRouter(prefix="/auth", tags=["auth"])


class AuthMeResponse(BaseModel):
    user_id: str | None
    email: str | None
    full_name: str | None
    organization_id: str
    organization_name: str
    role: str
    permissions: list[str]
    is_demo: bool


@router.get("/me", response_model=AuthMeResponse)
def get_current_auth_context(ctx: AuthContext = Depends(get_auth_context)) -> AuthMeResponse:
    """Return the verified user, active organization, role, and permissions."""
    perms = sorted(p.value for p in ROLE_PERMISSIONS.get(ctx.role, frozenset()))
    return AuthMeResponse(
        user_id=str(ctx.user_profile.id) if ctx.user_profile else None,
        email=ctx.user_profile.email if ctx.user_profile else None,
        full_name=ctx.user_profile.full_name if ctx.user_profile else "Demo Visitor",
        organization_id=str(ctx.organization.id),
        organization_name=ctx.organization.name,
        role=ctx.role.value,
        permissions=perms,
        is_demo=ctx.is_demo,
    )
