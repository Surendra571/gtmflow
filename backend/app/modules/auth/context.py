from dataclasses import dataclass

from app.database.models import Organization, OrganizationMembership, UserProfile
from app.modules.auth.permissions import Permission, Role, has_permission


@dataclass(frozen=True)
class AuthContext:
    """Verified server-side authentication and tenant authorization context."""

    user_profile: UserProfile | None
    organization: Organization
    membership: OrganizationMembership | None
    role: Role
    is_demo: bool

    def can(self, permission: Permission) -> bool:
        return has_permission(self.role, permission)
