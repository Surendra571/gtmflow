from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ImportType = Literal["accounts", "contacts", "combined"]
DuplicateStrategy = Literal["skip", "update", "flag"]


class ImportUploadResponse(BaseModel):
    batch_id: str
    filename: str
    total_rows: int
    headers: list[str]
    preview_rows: list[dict[str, str]]
    suggested_mapping: dict[str, str]
    r2_stored: bool


class ImportConfirmRequest(BaseModel):
    import_type: ImportType = "combined"
    column_mapping: dict[str, str] = Field(min_length=1)
    duplicate_strategy: DuplicateStrategy = "skip"


class ImportBatchSummary(BaseModel):
    id: str
    filename: str
    status: str
    import_type: str | None = None
    duplicate_strategy: str | None = None
    total_rows: int
    processed_rows: int
    valid_rows: int
    duplicate_rows: int
    error_rows: int
    progress: int
    job_id: str | None = None
    error_summary: dict | None = None
    created_at: datetime
    completed_at: datetime | None = None


class ImportRowErrorItem(BaseModel):
    row_number: int
    error_message: str
    raw_data: dict


class ImportBatchDetailResponse(ImportBatchSummary):
    sample_errors: list[ImportRowErrorItem] = []


class PaginatedImportBatchesResponse(BaseModel):
    items: list[ImportBatchSummary]
    total: int
    page: int
    page_size: int
    total_pages: int
