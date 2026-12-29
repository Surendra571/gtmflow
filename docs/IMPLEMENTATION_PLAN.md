# GTMFlow — Phased Implementation Plan

## Phase 0: Project Scaffolding & Tooling
- Initialize monorepo structure: `backend/`, `frontend/`, `docs/`.
- Configure Backend (`Python 3.12+`, `uv` or `pyproject.toml`, FastAPI, SQLAlchemy 2.0, Alembic, Celery, Redis, Pytest, HTTPX, Ruff).
- Configure Frontend (`Vite`, `React`, `TypeScript`, `Tailwind CSS`, `shadcn/ui`, `Vitest`, `React Testing Library`, `@clerk/clerk-react`, `@tanstack/react-query`).
- Set up `.env.example` files for backend and frontend (all secrets via env vars).
- Implement `GET /api/v1/health` and verify DB + Redis connectivity.

## Phase 1: Core Database, Auth, Tenant Isolation & Demo Mode
- Implement SQLAlchemy 2.0 models and initial Alembic migration for all tables in `docs/DATABASE.md`.
- Implement `auth` module: Clerk JWT JWKS verification, user/org/membership resolution, RBAC dependencies (`require_role`), and `require_writable_org` demo guard.
- Implement `demo` module: deterministic seed script for fictional demo organization (`is_demo = true`) with realistic fictional B2B companies, contacts, deterministic ICP scores, AI research reports, and buying signals.
- Write Pytest tenant isolation & demo read-only integration tests.

## Phase 2: Prospect Import, Normalization & Deduplication
- Implement `core/storage.py` (Cloudflare R2 S3-compatible client).
- Implement `imports` module: `POST /imports/upload`, column preview, `POST /imports/{batch_id}/confirm`, and Celery task `imports.process_batch`.
- Implement `prospects` module: normalization utilities (domain, company name, email), manual CRUD, deduplication detector (`exact_domain`, `normalized_name`), and `POST /deduplication/matches/{id}/resolve` (merge/dismiss).
- Write unit & integration tests for normalization, deduplication, and import parsing.

## Phase 3: Deterministic ICP Scoring & Company Enrichment
- Implement `icp` module: pure Python deterministic scoring engine evaluating `icp_profiles.rules_json` and `weights_json`, producing `icp_score`, `icp_tier`, and `icp_breakdown_json`.
- Implement `enrichment` module: pluggable enrichment adapter + Celery task `enrichment.enrich_company` that triggers deterministic re-scoring on completion.
- Write comprehensive unit tests proving scoring determinism and edge cases.

## Phase 4: AI Research & Buying Signals (xAI Grok API)
- Implement `research` module: `CompanyResearchOutput` Pydantic schema, `grok_client.py` (HTTPX async/sync client for xAI Grok API), and Celery task `research.run_company_research`.
- Persist validated `ai_research_reports` and `buying_signals`; handle API/validation failures cleanly without fabricating results.
- Write Pytest tests with mocked HTTPX responses (valid schema, invalid JSON, API 429/500).

## Phase 5: Human Approval Gate, HubSpot Sync & Notifications
- Implement `approvals` module: queue endpoint, `approve` / `reject` / `batch-decision` endpoints, immutable `approval_decisions` snapshots.
- Implement `crm_sync` module: Fernet/AES-GCM credential encryption, `hubspot_client.py` (idempotent company & contact upsert), `POST /crm-sync/sync` with strict `approval_status == "approved"` enforcement, and `crm_sync_logs`.
- Implement `notifications` module: Resend transactional email client + Celery tasks for import/sync completion.
- Write integration tests verifying unapproved records and demo records can never sync to HubSpot.

## Phase 6: Frontend Application (React + TypeScript + shadcn/ui)
- Build public landing page (`/`) and Read-Only Demo entry (`/demo`) with persistent Demo Mode banner.
- Integrate Clerk authentication (`/sign-in`, `/sign-up`) and API client with automatic Bearer token / `X-Demo-Mode` header.
- Build App Shell and all pages:
  - Dashboard (`/app/dashboard`)
  - Imports & Column Mapper (`/app/imports`)
  - Prospects & Deduplication (`/app/prospects`)
  - Company Detail & ICP/AI/Approval Workspace (`/app/prospects/:id`)
  - Approval Queue (`/app/approvals`)
  - HubSpot Sync & Logs (`/app/sync`)
  - Settings: ICP Rules, HubSpot Config, Team (`/app/settings`)
- Write Vitest + React Testing Library tests for key components (Demo read-only guards, Approval Gate UI, Column Mapper, ICP Breakdown).

## Phase 7: End-to-End Verification & Deployment Prep
- Run full backend Pytest suite and frontend Vitest suite.
- Verify Alembic migrations on clean Neon Postgres branch.
- Document deployment configuration for Cloudflare Pages (frontend) and backend + Celery worker hosting.
