import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

TriggerType = Literal[
    "new_account_imported",
    "new_contact_imported",
    "enrichment_completed",
    "high_icp_score_reached",
    "buying_signal_detected",
    "ai_research_completed",
    "approval_granted",
    "scheduled_execution",
]

ActionType = Literal[
    "normalize_record",
    "deduplicate_record",
    "enrich_account",
    "calculate_icp_score",
    "start_ai_research",
    "create_approval_request",
    "send_notification",
    "request_crm_sync",
]


class WorkflowCondition(BaseModel):
    field: str = Field(min_length=1, max_length=64)
    op: Literal["eq", "neq", "gte", "lte", "contains"] = "eq"
    value: str | int | float | bool


class RetryPolicy(BaseModel):
    max_retries: int = Field(default=3, ge=0, le=5)
    backoff_base_seconds: int = Field(default=2, ge=1, le=60)


class WorkflowStepInput(BaseModel):
    step_type: ActionType
    config_json: dict[str, Any] = Field(default_factory=dict)


class WorkflowCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    trigger_type: TriggerType
    conditions: list[WorkflowCondition] = Field(default_factory=list)
    retry_policy: RetryPolicy = Field(default_factory=RetryPolicy)
    steps: list[WorkflowStepInput] = Field(min_length=1, max_length=10)
    is_active: bool = True


class WorkflowStepResponse(BaseModel):
    id: str
    step_order: int
    step_type: str
    config_json: dict[str, Any]


class WorkflowResponse(BaseModel):
    id: str
    organization_id: str
    name: str
    trigger_type: str
    conditions: list[dict[str, Any]]
    retry_policy: dict[str, Any]
    is_active: bool
    steps: list[WorkflowStepResponse]
    created_at: datetime


class TriggerWorkflowRequest(BaseModel):
    account_id: uuid.UUID | None = None
    idempotency_key: str | None = None


class StepResultItem(BaseModel):
    step_order: int
    step_type: str
    status: str
    detail: str
    executed_at: str


class ExecutionResponse(BaseModel):
    id: str
    workflow_id: str
    workflow_name: str
    account_id: str | None
    account_name: str | None
    status: str
    step_results: list[StepResultItem]
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
