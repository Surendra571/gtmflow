import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session


def set_rls_organization_id(db: Session, organization_id: uuid.UUID) -> None:
    """Set PostgreSQL session-local tenant context for Row-Level Security defense in depth."""
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('app.current_organization_id', :org_id, true)"),
            {"org_id": str(organization_id)},
        )
