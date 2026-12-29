import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import (
    Base,
    JsonbType,
    SoftDeleteMixin,
    TenantScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class Account(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, TenantScopedMixin):
    __tablename__ = "accounts"
    __table_args__ = (
        Index("ix_accounts_org_norm_domain", "organization_id", "normalized_domain"),
        Index("ix_accounts_org_approval_score", "organization_id", "approval_status", "icp_score"),
        Index("ix_accounts_org_sync_status", "organization_id", "sync_status"),
        Index(
            "uq_accounts_org_norm_domain_active",
            "organization_id",
            "normalized_domain",
            unique=True,
            postgresql_where=text("normalized_domain IS NOT NULL AND deleted_at IS NULL"),
            sqlite_where=text("normalized_domain IS NOT NULL AND deleted_at IS NULL"),
        ),
    )

    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("import_batches.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    normalized_domain: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    website_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    industry: Mapped[str | None] = mapped_column(String(255), nullable=True)
    employee_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    employee_range: Mapped[str | None] = mapped_column(String(64), nullable=True)
    annual_revenue_range: Mapped[str | None] = mapped_column(String(64), nullable=True)
    hq_country: Mapped[str | None] = mapped_column(String(128), nullable=True)
    hq_city: Mapped[str | None] = mapped_column(String(128), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    qualification_status: Mapped[str] = mapped_column(
        String(32), default="unqualified", nullable=False
    )
    enrichment_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    last_enriched_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    icp_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    icp_tier: Mapped[str | None] = mapped_column(String(8), nullable=True)
    approval_status: Mapped[str] = mapped_column(
        String(32), default="pending_review", nullable=False
    )

    hubspot_company_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sync_status: Mapped[str] = mapped_column(String(32), default="not_synced", nullable=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(JsonbType, nullable=True)

    account_contacts: Mapped[list["AccountContact"]] = relationship(
        back_populates="account",
        cascade="all, delete-orphan",
    )


class Contact(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, TenantScopedMixin):
    __tablename__ = "contacts"
    __table_args__ = (
        Index("ix_contacts_org_norm_email", "organization_id", "normalized_email"),
        Index(
            "uq_contacts_org_norm_email_active",
            "organization_id",
            "normalized_email",
            unique=True,
            postgresql_where=text("normalized_email IS NOT NULL AND deleted_at IS NULL"),
            sqlite_where=text("normalized_email IS NOT NULL AND deleted_at IS NULL"),
        ),
    )

    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("import_batches.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    first_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    normalized_email: Mapped[str | None] = mapped_column(String(320), nullable=True, index=True)
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    department: Mapped[str | None] = mapped_column(String(128), nullable=True)
    seniority: Mapped[str | None] = mapped_column(String(64), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    contact_status: Mapped[str] = mapped_column(
        String(32), default="pending_enrichment", nullable=False
    )
    hubspot_contact_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(JsonbType, nullable=True)

    account_contacts: Mapped[list["AccountContact"]] = relationship(
        back_populates="contact",
        cascade="all, delete-orphan",
    )


class AccountContact(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantScopedMixin):
    __tablename__ = "account_contacts"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "account_id", "contact_id", name="uq_org_account_contact"
        ),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    contact_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("contacts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    role_label: Mapped[str | None] = mapped_column(String(128), nullable=True)

    account: Mapped["Account"] = relationship(back_populates="account_contacts")
    contact: Mapped["Contact"] = relationship(back_populates="account_contacts")
