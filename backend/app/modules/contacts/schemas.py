import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.modules.normalization.utils import normalize_phone, validate_and_normalize_email


class ContactCreate(BaseModel):
    first_name: str | None = Field(default=None, max_length=128)
    last_name: str | None = Field(default=None, max_length=128)
    email: str | None = Field(default=None, max_length=320)
    title: str | None = Field(default=None, max_length=255)
    department: str | None = Field(default=None, max_length=128)
    seniority: str | None = Field(default=None, max_length=64)
    phone: str | None = Field(default=None, max_length=64)
    linkedin_url: str | None = Field(default=None, max_length=512)
    contact_status: str = Field(default="verified", max_length=32)
    account_id: uuid.UUID | None = None
    is_primary: bool = False

    @field_validator("email")
    @classmethod
    def _validate_email(cls, v: str | None) -> str | None:
        return validate_and_normalize_email(v)

    @field_validator("phone")
    @classmethod
    def _validate_phone(cls, v: str | None) -> str | None:
        return normalize_phone(v)


class ContactUpdate(BaseModel):
    first_name: str | None = Field(default=None, max_length=128)
    last_name: str | None = Field(default=None, max_length=128)
    email: str | None = Field(default=None, max_length=320)
    title: str | None = Field(default=None, max_length=255)
    department: str | None = Field(default=None, max_length=128)
    seniority: str | None = Field(default=None, max_length=64)
    phone: str | None = Field(default=None, max_length=64)
    linkedin_url: str | None = Field(default=None, max_length=512)
    contact_status: str | None = Field(default=None, max_length=32)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, v: str | None) -> str | None:
        return validate_and_normalize_email(v)

    @field_validator("phone")
    @classmethod
    def _validate_phone(cls, v: str | None) -> str | None:
        return normalize_phone(v)


class AssociateAccountRequest(BaseModel):
    account_id: uuid.UUID
    is_primary: bool = False
    role_label: str | None = Field(default=None, max_length=128)


class ContactResponse(BaseModel):
    id: str
    organization_id: str
    first_name: str | None
    last_name: str | None
    email: str | None
    normalized_email: str | None
    title: str | None
    department: str | None
    seniority: str | None
    phone: str | None
    linkedin_url: str | None
    contact_status: str
    account_id: str | None = None
    account_name: str | None = None
    created_at: datetime
    updated_at: datetime


class PaginatedContactsResponse(BaseModel):
    items: list[ContactResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


ContactSortField = Literal["first_name", "last_name", "email", "created_at"]
