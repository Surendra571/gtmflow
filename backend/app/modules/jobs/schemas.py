"""Pydantic schemas for background jobs, outbox events, and worker health."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class BackgroundJobResponse(BaseModel):
    id: str
    organization_id: str
    celery_task_id: str
    job_type: str
    target_type: str | None = None
    target_id: str | None = None
    status: str
    progress: int
    error_message: str | None = None
    correlation_id: str | None = None
    idempotency_key: str | None = None
    attempt: int = 0
    max_retries: int = 3
    dead_letter: bool = False
    failure_type: str | None = None
    metadata_json: dict[str, Any] | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class BackgroundJobListResponse(BaseModel):
    items: list[BackgroundJobResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class BackgroundJobStatusResponse(BaseModel):
    id: str
    celery_task_id: str
    status: str
    progress: int
    error_message: str | None = None
    dead_letter: bool = False
    attempt: int = 0
    max_retries: int = 3
    correlation_id: str | None = None


class OutboxEventResponse(BaseModel):
    id: str
    event_type: str
    aggregate_type: str
    aggregate_id: str
    status: str
    retry_count: int
    payload_json: dict[str, Any]
    published_at: datetime | None = None
    created_at: datetime


class WorkerHealthResponse(BaseModel):
    status: str
    redis_reachable: bool
    redis_error: str | None = None
    active_workers: list[str]
    worker_count: int
    queue_counts: dict[str, int]
    outbox_pending: int
    outbox_dead_letter: int
    checked_at: datetime
