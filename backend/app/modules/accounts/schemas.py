from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.modules.normalization.utils import normalize_domain, validate_website_url


class AccountCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    domain: str | None = Field(default=None, max_length=255)
    website_url: str | None = Field(default=None, max_length=512)
    industry: str | None = Field(default=None, max_length=255)
    employee_count: int | None = Field(default=None, ge=1)
    employee_range: str | None = Field(default=None, max_length=64)
    hq_country: str | None = Field(default=None, max_length=128)
    hq_city: str | None = Field(default=None, max_length=128)
    description: str | None = None
    icp_score: int | None = Field(default=None, ge=0, le=100)
    icp_tier: str | None = Field(default=None, max_length=8)
    qualification_status: str = Field(default="unqualified", max_length=32)
    assigned_user_id: str | None = None

    @field_validator("domain")
    @classmethod
    def _validate_domain(cls, v: str | None) -> str | None:
        return normalize_domain(v)

    @field_validator("website_url")
    @classmethod
    def _validate_url(cls, v: str | None) -> str | None:
        return validate_website_url(v)


class AccountUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    domain: str | None = Field(default=None, max_length=255)
    website_url: str | None = Field(default=None, max_length=512)
    industry: str | None = Field(default=None, max_length=255)
    employee_count: int | None = Field(default=None, ge=1)
    employee_range: str | None = Field(default=None, max_length=64)
    hq_country: str | None = Field(default=None, max_length=128)
    hq_city: str | None = Field(default=None, max_length=128)
    description: str | None = None
    qualification_status: str | None = Field(default=None, max_length=32)

    @field_validator("domain")
    @classmethod
    def _validate_domain(cls, v: str | None) -> str | None:
        return normalize_domain(v)

    @field_validator("website_url")
    @classmethod
    def _validate_url(cls, v: str | None) -> str | None:
        return validate_website_url(v)


class AccountResponse(BaseModel):
    id: str
    organization_id: str
    name: str
    normalized_name: str
    domain: str | None
    normalized_domain: str | None
    website_url: str | None
    industry: str | None
    employee_count: int | None
    employee_range: str | None
    hq_country: str | None
    hq_city: str | None
    description: str | None
    qualification_status: str
    enrichment_status: str
    last_enriched_at: datetime | None
    icp_score: int | None
    icp_tier: str | None
    approval_status: str
    sync_status: str
    created_at: datetime
    updated_at: datetime


class PaginatedAccountsResponse(BaseModel):
    items: list[AccountResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


AccountSortField = Literal["name", "icp_score", "created_at", "updated_at"]
SortOrder = Literal["asc", "desc"]
