from enum import StrEnum


class Role(StrEnum):
    """GTMFlow organization roles."""

    ADMIN = "admin"
    GTM_OPS_MANAGER = "gtm_ops_manager"
    SALES_REP = "sales_rep"


class Permission(StrEnum):
    """Fine-grained RBAC permissions."""

    # Administrator
    ORG_MANAGE = "org:manage"
    MEMBERS_MANAGE = "members:manage"
    INTEGRATIONS_CONFIGURE = "integrations:configure"
    ICP_CONFIGURE = "icp:configure"
    ACCOUNTS_READ_ALL = "accounts:read_all"

    # GTM Operations Manager
    IMPORTS_CREATE = "imports:create"
    ACCOUNTS_ENRICH = "accounts:enrich"
    RESEARCH_RUN = "research:run"
    APPROVALS_MANAGE = "approvals:manage"
    CRM_SYNC = "crm:sync"

    # Sales Representative
    ACCOUNTS_READ_ASSIGNED = "accounts:read_assigned"
    RESEARCH_READ = "research:read"
    WORKFLOWS_SALES = "workflows:sales"


SALES_REP_PERMISSIONS: frozenset[Permission] = frozenset(
    {
        Permission.ACCOUNTS_READ_ASSIGNED,
        Permission.RESEARCH_READ,
        Permission.WORKFLOWS_SALES,
    }
)

GTM_OPS_MANAGER_PERMISSIONS: frozenset[Permission] = SALES_REP_PERMISSIONS | frozenset(
    {
        Permission.ACCOUNTS_READ_ALL,
        Permission.IMPORTS_CREATE,
        Permission.ACCOUNTS_ENRICH,
        Permission.RESEARCH_RUN,
        Permission.APPROVALS_MANAGE,
        Permission.CRM_SYNC,
    }
)

ADMIN_PERMISSIONS: frozenset[Permission] = GTM_OPS_MANAGER_PERMISSIONS | frozenset(
    {
        Permission.ORG_MANAGE,
        Permission.MEMBERS_MANAGE,
        Permission.INTEGRATIONS_CONFIGURE,
        Permission.ICP_CONFIGURE,
    }
)

ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.ADMIN: ADMIN_PERMISSIONS,
    Role.GTM_OPS_MANAGER: GTM_OPS_MANAGER_PERMISSIONS,
    Role.SALES_REP: SALES_REP_PERMISSIONS,
}


def has_permission(role: Role, permission: Permission) -> bool:
    """Return True if the given role grants the requested permission."""
    return permission in ROLE_PERMISSIONS.get(role, frozenset())


def map_clerk_role(clerk_role: str | None) -> Role:
    """Map Clerk organization role strings to internal GTMFlow roles."""
    normalized = (clerk_role or "").strip().lower()
    if normalized in {"org:admin", "admin"}:
        return Role.ADMIN
    if normalized in {"org:gtm_ops_manager", "gtm_ops_manager", "operator"}:
        return Role.GTM_OPS_MANAGER
    return Role.SALES_REP
