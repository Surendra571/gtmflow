# GTMFlow Webhooks, Audit Logs & Operational Monitoring

## 1. Health & Readiness Endpoints

- **Liveness**: `GET /api/v1/health` — confirms the FastAPI process is serving HTTP requests.
- **Readiness**: `GET /api/v1/health/ready` — checks PostgreSQL (`database: connected | unreachable`) and Redis (`redis: connected | unreachable`). Returns `503 Service Unavailable` if PostgreSQL is unreachable.
- **Worker Cluster Health**: `GET /api/v1/workers/health` — reports Redis connectivity, active Celery worker ping responses, per-status job queue depths (`queued`, `running`, `retrying`, `completed`, `failed`, `dead_letter`), and transactional outbox counts.

## 2. Operational Monitoring Summary

`GET /api/v1/monitoring/summary` returns tenant-scoped operational telemetry:
- **API & Database Status**: `api_status`, `database_status`, and `worker_health`
- **Background Jobs**: total, completed, failed, dead-letter, running, and queued counts
- **Import Statistics**: total/completed/failed batches, total valid rows, total error rows
- **CRM Synchronization**: total syncs, succeeded, failed
- **AI Research Telemetry**: total runs, completed/failed counts, average request latency (`avg_latency_ms`), and total token usage (`total_tokens`)
- **Integration Errors**: recent CRM sync and webhook processing errors (with secrets and Bearer tokens redacted)

## 3. Signed Webhooks

- **Ingress**: `POST /api/v1/webhooks/{provider}` (`hubspot`, `clerk`, `resend`)
- **Signature Verification**:
  - HubSpot: HMAC-SHA256 (`X-HubSpot-Signature-256` / `X-HubSpot-Signature`) verified with `HUBSPOT_WEBHOOK_SECRET`
  - Clerk / Resend: Svix HMAC-SHA256 (`svix-id`, `svix-timestamp`, `svix-signature`) verified with `CLERK_WEBHOOK_SECRET` / `RESEND_WEBHOOK_SECRET`
  - Invalid or missing signatures are rejected with `401 INVALID_WEBHOOK_SIGNATURE`.
- **Deduplication & Idempotency**: Incoming events are stored in `webhook_events` with a unique constraint on `(provider, external_event_id)`. Duplicate deliveries return `202` with `deduplicated: true` without re-enqueueing, and `process_webhook_event_sync` guards against repeated side effects when `status == "processed"`.

## 4. Immutable Audit Logs & Secret Redaction

- **Append-Only**: `audit_logs` has no update or delete API endpoints.
- **Secret & PII Redaction**: `redact_sensitive_data()` recursively masks keys containing `secret`, `token`, `password`, `api_key`, `authorization`, `credential`, `ssn`, or `credit_card`, masks emails/phones, and strips `Bearer ...` tokens before persistence or monitoring output.
- **Tenant Isolation**: `GET /api/v1/audit-logs` always filters by `ctx.organization.id` resolved from the verified authentication context.
