# GTMFlow Background Workers & Operations Guide

GTMFlow runs asynchronous workloads using **Celery + Redis** with PostgreSQL-backed job persistence (`background_jobs`), a transactional outbox (`outbox_events`), and structured JSON logging.

## Architecture & Queues

- **Broker**: Redis (`CELERY_BROKER_URL`)
- **Result Backend**: Redis (`CELERY_RESULT_BACKEND`)
- **Queues**:
  - `high_priority`: `crm.sync_account`, `approvals.send_approval_notification`, `jobs.dispatch_outbox_events`
  - `default`: `ingestion.process_import_batch`, `normalization.normalize_account`, `deduplication.scan_account`, `enrichment.enrich_account`, `scoring.evaluate_account`, `research.run_company_research`, `automation.execute_workflow`, `automation.run_scheduled_workflows`
  - `dead_letter`: terminal failure tracking and manual operator replay

## Reliability Guarantees

- **Bounded Retries & Exponential Backoff with Jitter**: Tasks retry only transient errors (`OSError`, `ConnectionError`, `HubSpotTransientError`, `EnrichmentTransientError`, `XaiTransientError`, `AutomationTransientError`) using `retry_backoff=True`, `retry_jitter=True`, `retry_backoff_max=300`, and `max_retries=3` (or `4` for HubSpot sync).
- **Idempotency & Duplicate Protection**: `enqueue_job()` checks active `BackgroundJob` records (`queued`, `running`, `retrying`) for the same `(organization_id, job_type, idempotency_key)` before dispatching to Celery.
- **Task Timeouts**: `task_soft_time_limit=120` seconds, `task_time_limit=180` seconds.
- **Late Acknowledgment & Worker Restart Safety**: `task_acks_late=True`, `task_reject_on_worker_lost=True`, `worker_prefetch_multiplier=1`, and `visibility_timeout=3600` ensure unacknowledged tasks are re-queued if a worker crashes or restarts mid-flight.
- **Dead-Letter Handling**: `HardenedTask.on_failure` transitions retry-exhausted or permanent-error jobs to `status="dead_letter"`, records `AuditLog` + `ActivityEvent` + `OutboxEvent`, and preserves the failure reason for operator inspection and manual retry via `POST /api/v1/jobs/{job_id}/retry`.
- **Correlation IDs & Structured Logging**: Enqueued tasks propagate `correlation_id` and `organization_id` headers into `request_id_ctx` and `organization_id_ctx` so every JSON log line includes `request_id` and `organization_id`.
- **Transactional Outbox**: Critical domain events are written to `outbox_events` inside the business transaction and published by Celery Beat (`jobs.dispatch_outbox_events` every 30s) with bounded retries and dead-lettering.

## Starting & Stopping Workers

### Local (Docker Compose)

```bash
docker compose up -d redis postgres worker
# Run Celery Beat for periodic outbox dispatch & scheduled automations:
docker compose exec worker celery -A app.workers.celery_app:celery_app beat --loglevel=info
```

### Direct CLI (Development / Staging)

```bash
cd backend
celery -A app.workers.celery_app:celery_app worker -Q high_priority,default --loglevel=info --concurrency=4
celery -A app.workers.celery_app:celery_app beat --loglevel=info
```

### Graceful Shutdown

Send `SIGTERM` (e.g., `docker compose stop worker` or `Ctrl+C` once). Celery stops accepting new tasks, finishes in-flight tasks before exiting, and logs `"Celery worker shutting down gracefully"`. Any unacked task is re-queued by Redis because `task_acks_late=True`.

## Monitoring & Health Checks

- **API Worker Health Check**: `GET /api/v1/workers/health` returns Redis reachability, active Celery worker ping responses, per-status `queue_counts` (`queued`, `running`, `retrying`, `completed`, `failed`, `dead_letter`), and `outbox_pending` / `outbox_dead_letter` counts.
- **Job Inspection & Replay**:
  - `GET /api/v1/jobs?status=dead_letter` — inspect failed/dead-lettered jobs
  - `GET /api/v1/jobs/{job_id}` — full job metadata, correlation ID, attempt count, and failure reason
  - `GET /api/v1/jobs/{job_id}/status` — lightweight polling status
  - `POST /api/v1/jobs/{job_id}/retry` — replay a failed or dead-lettered job
  - `GET /api/v1/jobs/outbox` — inspect transactional outbox state
- **CLI Ping**:
  ```bash
  celery -A app.workers.celery_app:celery_app inspect ping
  celery -A app.workers.celery_app:celery_app inspect active
  ```
