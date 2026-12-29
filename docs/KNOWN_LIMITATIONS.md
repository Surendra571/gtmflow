# GTMFlow — Known Limitations

**Updated:** 2026-12-29

1. **External API Credentials Required for Live Integrations**
   - **HubSpot Live Sync:** `test_hubspot_live_sandbox_connection_smoke` is skipped in `pytest` because `HUBSPOT_TEST_ACCESS_TOKEN` is not configured in the local test environment. All HubSpot sync tests pass against mocked responses.
   - **AI Research Provider:** Live AI company research requires a configured provider API key in the backend environment; without it, authenticated workspaces return a configuration error and only public demo mode displays explicitly labeled cached demo research.
   - **Resend Email Alerts:** Transactional email alerts dispatch only when `RESEND_API_KEY` is configured; in-app notifications are always recorded in the Activity Center.
   - **Clerk Production Keys:** Production Clerk domain/keys must be configured before deploying live authentication.

2. **Demo Seed Script Flush Ordering on PostgreSQL (`backend/scripts/seed_demo.py`)**
   - Migrations `0001`–`0004` were applied to the Neon `production` branch, but running `seed_demo.py` against PostgreSQL encountered a `ForeignKeyViolation` on `ai_agent_runs` because `AiAgentRun` rows were flushed before `Account` rows in batch insertion (SQLite tests did not surface this because SQLite disables FK enforcement by default).
   - **Workaround / Fix Needed:** Flush `Account` (and parent) records before inserting `AiAgentRun` records in `backend/app/modules/demo/seed.py` before running the demo seed script against Neon PostgreSQL.

3. **Non-Blocking Frontend Tooling Warnings**
   - `eslint .` reports `0` errors and `3` `react-refresh/only-export-components` warnings in `AuthSessionContext.tsx`, `Toast.tsx`, and `AppLayout.tsx`.
   - `vitest` logs React `act(...)` warnings in `FrontendFlows.test.tsx` (`ApprovalsPage`, `ToastProvider`, `ImportsPage`) and React Router v7 future-flag warnings; all `8` assertions pass.

4. **Local vs. Hosted Worker & Storage**
   - Cloudflare R2 integration was removed from the active ingestion import path per project direction; local/disk storage or configured object storage must match the target Render worker filesystem/ephemeral storage expectations.
   - Live Render API, Render Celery worker, Redis instance, and Vercel frontend have not been deployed to public URLs yet.
