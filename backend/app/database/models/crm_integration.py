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


class CrmConnection(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, TenantScopedMixin):
    """Stores encrypted CRM credentials; never stores plaintext OAuth tokens or API secrets."""

    __tablename__ = "crm_connections"
    __table_args__ = (
        UniqueConstraint("organization_id", "provider", name="uq_crm_conn_org_provider"),
    )

    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    portal_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    encrypted_credentials: Mapped[str] = mapped_column(Text, nullable=False)
    credential_key_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    metadata_json: Mapped[dict | None] = mapped_column(JsonbType, nullable=True)

    field_mappings: Mapped[list["CrmFieldMapping"]] = relationship(
        back_populates="crm_connection",
        cascade="all, delete-orphan",
    )


class CrmFieldMapping(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantScopedMixin):
    __tablename__ = "crm_field_mappings"
    __table_args__ = (
        UniqueConstraint(
            "crm_connection_id",
            "source_field",
            "target_property",
            name="uq_crm_mapping_conn_fields",
        ),
    )

    crm_connection_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("crm_connections.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_field: Mapped[str] = mapped_column(String(128), nullable=False)
    target_property: Mapped[str] = mapped_column(String(128), nullable=False)
    direction: Mapped[str] = mapped_column(String(32), default="outbound", nullable=False)
    is_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    transform_config_json: Mapped[dict | None] = mapped_column(JsonbType, nullable=True)

    crm_connection: Mapped["CrmConnection"] = relationship(back_populates="field_mappings")


class CrmSyncLog(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantScopedMixin):
    __tablename__ = "crm_sync_logs"
    __table_args__ = (
        Index("ix_crm_sync_logs_org_account_status", "organization_id", "account_id", "status"),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    crm_connection_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("crm_connections.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    request_payload_json: Mapped[dict | None] = mapped_column(JsonbType, nullable=True)
    response_payload_json: Mapped[dict | None] = mapped_column(JsonbType, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempt_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
