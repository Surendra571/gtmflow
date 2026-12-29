from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ScanDuplicatesRequest(BaseModel):
    fuzzy_threshold: float = Field(default=0.82, ge=0.5, le=1.0)


class AccountMergeSide(BaseModel):
    id: str
    name: str
    domain: str | None
    industry: str | None
    employee_count: int | None
    hq_country: str | None
    icp_score: int | None
    contact_count: int


class MergeFieldPreview(BaseModel):
    field: str
    primary_value: str | None
    secondary_value: str | None
    resulting_value: str | None


class MergePreviewResponse(BaseModel):
    primary_account: AccountMergeSide
    secondary_account: AccountMergeSide
    fields: list[MergeFieldPreview]
    contacts_to_relink: int


class DuplicateMatchSummary(BaseModel):
    id: str
    match_type: str
    confidence: float
    status: str
    is_safe_exact: bool
    source_account_id: str
    source_account_name: str
    source_domain: str | None
    matched_account_id: str
    matched_account_name: str
    matched_domain: str | None
    created_at: datetime
    resolved_at: datetime | None = None


class DuplicateMatchDetailResponse(DuplicateMatchSummary):
    merge_preview: MergePreviewResponse


class ApproveMergeRequest(BaseModel):
    primary_account_id: str | None = None
    notes: str | None = None


class MergeHistoryResponse(BaseModel):
    id: str
    primary_account_id: str
    merged_account_id: str | None
    merged_by_user_id: str | None
    merge_snapshot_json: dict
    created_at: datetime


MatchStatusFilter = Literal["pending", "merged", "dismissed", "all"]
