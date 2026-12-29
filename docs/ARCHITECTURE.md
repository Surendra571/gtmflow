# GTMFlow — System Architecture

## 1. Architectural Style

GTMFlow is built as a **Modular Monolith** (FastAPI + SQLAlchemy 2.0) paired with a **separate Celery Worker** process backed by Redis, a **Neon PostgreSQL** database, and a **React + TypeScript SPA** frontend.

Microservices are intentionally avoided to keep deployment, transactional integrity, local development, and refactoring simple while preserving strict internal module boundaries.

```
+-------------------------------------------------------------------+
|                        Frontend (Cloudflare Pages)                |
|         React + TypeScript + Vite + Tailwind + shadcn/ui          |
|                 Clerk React SDK  |  TanStack Query                |
+---------------------------------+---------------------------------+
                                  | HTTPS (REST JSON + Clerk JWT)
                                  v
+-------------------------------------------------------------------+
|                   Backend API (FastAPI - Python 3.12+)            |
|  Auth/Tenant Middleware -> Module Routers -> Application Services |
+--------+--------------------+--------------------+----------------+
         |                    |                    |
         | SQLAlchemy 2.0     | Enqueue Tasks      | Presigned/Upload
         v                    v                    v
+----------------+   +----------------+   +-------------------------+
| Neon Postgres  |   |     Redis      |   |     Cloudflare R2       |
|  (Primary DB)  |   | (Celery Broker |   |   (CSV/XLSX Imports)    |
+----------------+   |  & Result)     |   +-------------------------+
         ^           +-------+--------+
         |                   | Consume Tasks
         |                   v
+--------+----------------------------------------------------------+
|                    Celery Worker (Python 3.12+)                   |
|  Import Parser | Normalizer/Dedup | Enricher | Grok AI | HubSpot  |
+--------+--------------------+--------------------+----------------+
         |                    |                    |
         v                    v                    v
  [xAI Grok API]       [HubSpot API]         [Resend API]
```

---

## 2. Backend Module Boundaries (`backend/app/`)

Each business capability lives in its own module under `backend/app/modules/<module_name>/` with a consistent internal layout:
- `router.py`: FastAPI HTTP endpoints, request/response validation, dependency injection.
- `schemas.py`: Pydantic v2 DTOs (input/output models).
- `service.py`: Business logic, orchestration, permission/demo guards.
- `repository.py`: Tenant-scoped SQLAlchemy 2.0 queries (all queries require `organization_id`).
- `models.py`: SQLAlchemy ORM models (or imported from `app/db/models/` if shared across FKs).
- `tasks.py`: Celery task definitions delegating to `service.py` / domain helpers.

### Module Inventory

| Module | Responsibility | Allowed Dependencies |
|---|---|---|
| `core` | Config (`pydantic-settings`), DB engines/sessions, R2 client, Celery app, structured logging, encryption, exceptions | None (foundation layer) |
| `auth` | Clerk JWT verification, current user & org resolution, demo mode context, RBAC dependencies | `core`, `tenants` |
| `tenants` | Organizations, users, memberships, ICP profile CRUD, integration settings | `core` |
| `imports` | File upload to R2, CSV/XLSX parsing, column mapping, import batch lifecycle | `core`, `tenants`, `prospects`, `notifications` |
| `prospects` | Companies, contacts, normalization rules, deduplication matching & merging | `core`, `tenants` |
| `enrichment` | Firmographic enrichment orchestration & pluggable enrichment adapters | `core`, `prospects`, `icp` |
| `icp` | Deterministic Python ICP scoring engine & breakdown generator | `core`, `tenants`, `prospects` |
| `research` | xAI Grok API client, Pydantic-validated research reports & buying signals | `core`, `prospects` |
| `approvals` | Human review queue, approve/reject/edit workflow, immutable `approval_decisions` | `core`, `prospects`, `icp` |
| `crm_sync` | HubSpot API client, field mapping, idempotent upsert, `crm_sync_logs` | `core`, `tenants`, `prospects`, `approvals`, `notifications` |
| `notifications` | Resend API client, email templates for batch/sync events | `core` |
| `demo` | Fictional demo org seeding, read-only enforcement helpers | `core`, `tenants`, `prospects`, `icp`, `research` |

### Cross-Module Rules
- Modules communicate via **Python service interfaces** or **Celery task dispatch**, never by reaching into another module's private repository internals.
- **Database transactions**: API endpoints own their request-scoped transaction; Celery tasks own their task-scoped transaction per unit of work.
- **No circular imports**: `prospects` does not import `crm_sync` or `research`. Higher-level orchestration modules (`imports`, `approvals`, `crm_sync`) depend on lower-level domain modules (`prospects`, `icp`).

---

## 3. Background Job Architecture (Celery + Redis)

All slow, I/O-bound, or external-API-dependent operations run asynchronously in the Celery worker:

| Queue | Task Name | Trigger | Retry Policy |
|---|---|---|---|
| `imports` | `imports.process_batch` | User confirms column mapping | 3 retries, exponential backoff (for R2/DB transient errors) |
| `enrichment` | `enrichment.enrich_company` | Post-import or manual trigger | 3 retries, backoff + jitter |
| `scoring` | `icp.recalculate_org_scores` | ICP profile updated by Admin | 2 retries |
| `research` | `research.run_company_research` | Operator triggers AI research | 3 retries on 429/5xx; **no retry** on Pydantic validation failure after 1 repair attempt |
| `crm_sync` | `crm_sync.sync_approved_companies` | Operator clicks Sync on approved records | 4 retries on HubSpot 429/5xx; respects `Retry-After` |
| `notifications` | `notifications.send_email` | Batch/sync completion | 3 retries |

### Job Tracking & Idempotency
- Every dispatched Celery task creates or updates a `background_jobs` row with `organization_id`, `celery_task_id`, `job_type`, `status` (`queued`, `running`, `succeeded`, `failed`), and `progress`.
- Frontend polls `GET /api/v1/jobs/{job_id}` or list endpoints with TanStack Query refetch intervals while jobs are active.
- Tasks are idempotent: e.g., `crm_sync.sync_approved_companies` checks `approval_status == "approved"` and `hubspot_company_id` before creating records in HubSpot.

---

## 4. Integration Boundaries

All external services are wrapped behind dedicated adapter classes in `core/` or their owning module, using environment variables for credentials:

| External Service | Adapter Location | Boundary Contract |
|---|---|---|
| **Clerk** | `modules/auth/clerk.py` | Verifies RS256 JWTs via JWKS; extracts `clerk_user_id` and `clerk_org_id`. Never trusts client-supplied `organization_id` headers without membership verification. |
| **Neon PostgreSQL** | `core/database.py` | Async SQLAlchemy 2.0 (`asyncpg`) for FastAPI; Sync SQLAlchemy 2.0 (`psycopg`) for Celery & Alembic. SSL required (`sslmode=require`). |
| **Cloudflare R2** | `core/storage.py` | S3-compatible `boto3` client. Objects key-prefixed by `{organization_id}/imports/{batch_id}/{filename}`. |
| **xAI Grok API** | `modules/research/grok_client.py` | HTTPX client calling xAI chat/structured outputs endpoint. Validates every response with `CompanyResearchOutput.model_validate_json()`. |
| **HubSpot API** | `modules/crm_sync/hubspot_client.py` | HTTPX client using tenant's encrypted HubSpot token. Strictly blocked if `is_demo` is true or `approval_status != "approved"`. |
| **Resend** | `modules/notifications/resend_client.py` | HTTPX / official Resend SDK for transactional emails. |

---

## 5. Frontend Page Structure (`frontend/src/`)

Built with React, TypeScript, Vite, Tailwind CSS, and shadcn/ui.

### Route Map
- `/` — Public marketing landing page with "Launch Read-Only Demo" and "Sign In / Sign Up" (Clerk).
- `/sign-in/*`, `/sign-up/*` — Clerk hosted/embedded auth components.
- `/demo/*` — Enters the App Shell bound to the fictional read-only demo workspace (`X-Demo-Mode: true` or `/demo` token context).
- `/app` — Authenticated App Shell (Sidebar + Topbar with Org Switcher & Demo Banner when in demo):
  - `/app/dashboard` — KPI cards (Total Prospects, Tier A Count, Pending Approval, Synced to HubSpot), ICP tier distribution chart, recent background jobs.
  - `/app/imports` — Drag-and-drop CSV/XLSX upload, interactive column mapper, import batch history & error report download.
  - `/app/prospects` — Filterable/sortable company table (by ICP tier, approval status, sync status, industry), deduplication resolution drawer.
  - `/app/prospects/:id` — Full account workspace: normalized profile, contacts, deterministic ICP score breakdown (rule-by-rule), AI research report & buying signals, human approval controls, HubSpot sync status & logs.
  - `/app/approvals` — Focused human-in-the-loop review queue for `pending_review` companies with quick Approve / Reject actions.
  - `/app/sync` — HubSpot sync queue, sync history logs, and retry controls.
  - `/app/settings` — Tabs for ICP Rules Builder, HubSpot Integration, and Organization Members.

---

## 6. Key Risks & Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| **Cross-tenant data leak** | Critical | Enforce `organization_id` parameter in every repository method; add integration tests asserting cross-org 404/403; optionally pair with Postgres RLS. |
| **Demo mode mutation** | High | Dedicated `require_writable_org` FastAPI dependency on all `POST`/`PUT`/`PATCH`/`DELETE` routes that rejects `is_demo == true`. |
| **AI hallucination / invalid JSON** | Medium | Strict Pydantic validation on Grok responses; store `raw_structured_json` and `model_name`; surface validation errors rather than saving corrupt data. |
| **HubSpot rate limits (429) / partial sync** | Medium | Celery rate limiting + exponential backoff honoring `Retry-After`; per-company idempotent upsert with `crm_sync_logs`. |
| **Syncing unapproved records** | Critical | Dual enforcement: API router checks `approval_status == "approved"` before queuing, and Celery task re-verifies inside a DB transaction before calling HubSpot. |
| **Alembic / Async vs Sync DB mismatch** | Low | Share declarative `Base` and models; use `psycopg` (sync) for Alembic and Celery, `asyncpg` (async) for FastAPI. |
