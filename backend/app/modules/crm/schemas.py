import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class HubSpotTokenConnectRequest(BaseModel):
    access_token: str = Field(min_length=5)
    portal_id: str | None = Field(default=None, max_length=64)


class HubSpotOAuthAuthorizeResponse(BaseModel):
    authorize_url: str
    state: str


class HubSpotOAuthCallbackRequest(BaseModel):
    code: str = Field(min_length=1)
    state: str = Field(min_length=1)


class HubSpotConnectionStatusResponse(BaseModel):
    connected: bool
    provider: str = "hubspot"
    auth_mode: str | None = None
    portal_id: str | None = None
    last_verified_at: datetime | None = None
    health: str


class FieldMappingItem(BaseModel):
    source_field: str = Field(min_length=1, max_length=128)
    target_property: str = Field(min_length=1, max_length=128)
    direction: str = Field(default="outbound", max_length=32)
    is_required: bool = False


class SaveFieldMappingsRequest(BaseModel):
    mappings: list[FieldMappingItem] = Field(min_length=1)


class CrmSyncTriggerRequest(BaseModel):
    account_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)


class CrmSyncTriggerResponse(BaseModel):
    queued_jobs: list[dict[str, str]]


class CrmSyncLogResponse(BaseModel):
    id: str
    account_id: str
    account_name: str | None
    action: str
    status: str
    request_payload_json: dict[str, Any] | None
    response_payload_json: dict[str, Any] | None
    error_message: str | None
    attempt_number: int
    created_at: datetime
