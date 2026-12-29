# GTMFlow — Security & Tenant Isolation Specification

## 1. Core Security Principles

1. **Zero-Trust Tenant Resolution**: `organization_id` is **never** accepted as a trusted client-supplied query parameter, body field, or unverified header. It is always derived server-side from:
   - Verified Clerk JWT (`org_id` + `sub` validated against `organization_memberships`), OR
   - Explicit Demo Mode (`X-Demo-Mode: true`), which resolves exclusively to the fixed `is_demo = true` organization.
2. **Mandatory `organization_id` Scoping**: Every repository method that reads or writes tenant-owned data requires `organization_id: UUID` as its first explicit parameter and includes `.where(Model.organization_id == organization_id)`.
3. **Database-Level Defense in Depth (PostgreSQL RLS)**: In addition to application-layer filtering, tenant-owned tables can enforce Row-Level Security policies keyed on `current_setting('app.current_organization_id', true)::uuid`, set per transaction by the DB session dependency.
4. **Read-Only Public Demo Enforcement**:
   - Demo org records (`is_demo = true`) are seeded with 100% fictional companies and contacts.
   - A FastAPI dependency (`require_writable_org`) is attached to every `POST`, `PUT`, `PATCH`, and `DELETE` endpoint. If `ctx.is_demo` is `True`, it immediately raises `403 Forbidden (DEMO_READ_ONLY)`.
   - Demo mode cannot trigger external paid/mutating integrations (xAI Grok live calls, HubSpot sync, Resend emails, R2 uploads).

---

## 2. Authentication & Authorization (Clerk + RBAC)

- **JWT Verification**:
  - FastAPI verifies Clerk RS256 JWTs using Clerk's JWKS endpoint (cached in memory with TTL and key-rotation fallback).
  - Validates `iss`, `exp`, `nbf`, and `azp` (authorized party / frontend origin).
- **User & Org Provisioning**:
  - On first authenticated request (or via Clerk webhook), `users`, `organizations`, and `organization_memberships` are upserted transactionally.
- **Role-Based Access Control (RBAC)**:
  - `viewer`: Read-only access to dashboard, prospects, research, approvals queue, sync logs, jobs.
  - `operator`: `viewer` permissions + upload imports, edit prospects, resolve duplicates, trigger enrichment/AI research, approve/reject companies, trigger HubSpot sync.
  - `admin`: `operator` permissions + manage ICP profiles, configure HubSpot credentials, view audit logs, manage org settings.

---

## 3. Human-in-the-Loop & AI Guardrails

- **No Autonomous AI Approval**:
  - The `research` module has no write access to `companies.approval_status` or `crm_sync`.
  - `POST /companies/{id}/approve` requires an authenticated human `user_id` (`actor_type == "user"`) and is blocked in demo mode.
- **Deterministic ICP Scoring**:
  - `icp` module uses pure Python rule evaluation. No LLM API is imported or called during scoring.
- **Structured AI Output Validation**:
  - All xAI Grok responses are parsed via `CompanyResearchOutput.model_validate_json(...)` with strict types, enum constraints (`confidence: Literal["high", "medium", "low"]`), and URL/length validation.
- **HubSpot Sync Gate**:
  - Both the API endpoint (`POST /crm-sync/sync`) and the Celery task (`crm_sync.sync_approved_companies`) verify `company.approval_status == "approved"` and `org.is_demo == False` before calling HubSpot.

---

## 4. Secrets & Encryption

- **Environment Variables Only**:
  - `DATABASE_URL` (Neon Postgres)
  - `REDIS_URL`
  - `CLERK_SECRET_KEY`, `CLERK_JWKS_URL`, `CLERK_ISSUER`
  - `XAI_API_KEY`
  - `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME`
  - `RESEND_API_KEY`
  - `CREDENTIALS_ENCRYPTION_KEY` (32-byte Fernet/AES-GCM key for encrypting per-tenant HubSpot tokens in `crm_integrations.encrypted_credentials`)
- **Secret Redaction**:
  - Structured logger redacts `Authorization`, `api_key`, `token`, `password`, and `encrypted_credentials`.
  - API responses never return decrypted HubSpot tokens (`GET /integrations/hubspot` returns `is_connected: true` and `portal_id` only).

---

## 5. File Upload & Input Security

- **Import Files**:
  - Allowed extensions: `.csv`, `.xlsx` only.
  - Max file size enforced at API boundary (e.g., 10 MB).
  - Filenames sanitized before constructing R2 keys: `{organization_id}/imports/{batch_id}/{safe_filename}`.
  - CSV/XLSX formula injection protection when exporting or rendering cell values.
- **CORS & Headers**:
  - Strict `ALLOWED_ORIGINS` list (Cloudflare Pages domain + localhost dev).
  - Security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`).
