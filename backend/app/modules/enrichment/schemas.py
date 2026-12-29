from datetime import datetime

from pydantic import BaseModel


class EnrichTriggerResponse(BaseModel):
    job_id: str
    account_id: str
    status: str


class EnrichmentHistoryItemResponse(BaseModel):
    id: str
    account_id: str
    provider: str
    status: str
    enriched_fields_json: dict | None
    error_message: str | None
    created_at: datetime


class ActivityTimelineItemResponse(BaseModel):
    id: str
    action: str
    resource_type: str
    resource_id: str | None
    actor_type: str
    metadata_json: dict | None
    created_at: datetime
