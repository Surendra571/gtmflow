"""Add approval_type, reviewer, research link, proposed changes, and snapshot hash.

Revision ID: 0004_approval_fields
Revises: 0003_activity_events
Create Date: 2026-12-29 14:15:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_approval_fields"
down_revision: str | Sequence[str] | None = "0003_activity_events"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("approval_requests", sa.Column("assigned_reviewer_id", sa.Uuid(), nullable=True))
    op.add_column("approval_requests", sa.Column("ai_research_id", sa.Uuid(), nullable=True))
    op.add_column(
        "approval_requests",
        sa.Column(
            "approval_type",
            sa.String(length=64),
            server_default="ai_research_review",
            nullable=False,
        ),
    )
    op.add_column(
        "approval_requests",
        sa.Column("proposed_changes_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "approval_requests",
        sa.Column("approved_snapshot_hash", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "approval_requests",
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_approval_requests_reviewer",
        "approval_requests",
        "user_profiles",
        ["assigned_reviewer_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_approval_requests_research",
        "approval_requests",
        "ai_research",
        ["ai_research_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_approval_requests_assigned_reviewer_id",
        "approval_requests",
        ["assigned_reviewer_id"],
    )
    op.create_index(
        "ix_approval_requests_org_type",
        "approval_requests",
        ["organization_id", "approval_type"],
    )


def downgrade() -> None:
    op.drop_index("ix_approval_requests_org_type", table_name="approval_requests")
    op.drop_index("ix_approval_requests_assigned_reviewer_id", table_name="approval_requests")
    op.drop_constraint("fk_approval_requests_research", "approval_requests", type_="foreignkey")
    op.drop_constraint("fk_approval_requests_reviewer", "approval_requests", type_="foreignkey")
    op.drop_column("approval_requests", "expires_at")
    op.drop_column("approval_requests", "approved_snapshot_hash")
    op.drop_column("approval_requests", "proposed_changes_json")
    op.drop_column("approval_requests", "approval_type")
    op.drop_column("approval_requests", "ai_research_id")
    op.drop_column("approval_requests", "assigned_reviewer_id")
