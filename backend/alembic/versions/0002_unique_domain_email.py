"""Add partial unique indexes for active account domains and contact emails.

Revision ID: 0002_unique_domain_email
Revises: 0001_initial_schema
Create Date: 2026-12-29 13:15:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_unique_domain_email"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "uq_accounts_org_norm_domain_active",
        "accounts",
        ["organization_id", "normalized_domain"],
        unique=True,
        postgresql_where=sa.text("normalized_domain IS NOT NULL AND deleted_at IS NULL"),
    )
    op.create_index(
        "uq_contacts_org_norm_email_active",
        "contacts",
        ["organization_id", "normalized_email"],
        unique=True,
        postgresql_where=sa.text("normalized_email IS NOT NULL AND deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_contacts_org_norm_email_active", table_name="contacts")
    op.drop_index("uq_accounts_org_norm_domain_active", table_name="accounts")
