# GTMFlow Production Deployment & Operations Runbook

> **Deployment Architecture**:
> - **Frontend**: React + Vite on **Vercel** ([frontend/vercel.json](file:///d:/Founding-Projects/gtmflow/frontend/vercel.json))
> - **Backend API, Redis, Celery Worker & Beat**: **Render** ([render.yaml](file:///d:/Founding-Projects/gtmflow/render.yaml))
> - **Database**: **Neon PostgreSQL** (pooled `-pooler` for app/workers; direct unpooled for Alembic migrations)

---

## 1. Deployment Instructions

### A. Neon PostgreSQL
1. Provision a Neon project and production branch (`neon init` / `neon deploy`).
2. Copy both connection strings from Neon:
   - `DATABASE_URL` (pooled `-pooler` host) for `gtmflow-api`, `gtmflow-worker`, and `gtmflow-beat`.
   - `DATABASE_URL_UNPOOLED` (direct host, without `-pooler`) for `alembic upgrade head`.

### B. Render (API, Redis, Celery Worker, Celery Beat)
1. Push your repository to GitHub/GitLab.
2. In Render, select **New + -> Blueprint** and choose [render.yaml](file:///d:/Founding-Projects/gtmflow/render.yaml).
3. Render provisions `gtmflow-redis` (`noeviction`), `gtmflow-api` (`preDeployCommand: alembic upgrade head`), `gtmflow-worker`, and `gtmflow-beat`.
4. Populate all `sync: false` secrets in the Render Dashboard (see Section 2).
5. Render automatically terminates TLS (HTTPS) in front of `gtmflow-api`, and `gtmflow-api` emits HSTS (`Strict-Transport-Security`), `X-Content-Type-Options`, `X-Frame-Options`, and `Referrer-Policy` headers.

### C. Vercel (React + Vite Frontend)
1. Import the repository in Vercel with **Root Directory** set to `frontend`.
2. Vercel reads [frontend/vercel.json](file:///d:/Founding-Projects/gtmflow/frontend/vercel.json) (`npm run build` -> `dist`, SPA rewrites, and HTTPS/security headers).
3. Set `VITE_API_BASE_URL` (your Render API `https://...onrender.com` URL) and `VITE_CLERK_PUBLISHABLE_KEY` (`pk_live_...` or `pk_test_...`).
4. Update `CORS_ORIGINS` and `HUBSPOT_REDIRECT_URI` on Render to match your Vercel production domain.

---

## 2. Environment Variable Reference

| Variable | Service | Required | Description |
|---|---|---|---|
| `APP_ENV` | API / Worker | Yes | Set to `production` in Render |
| `LOG_LEVEL` | API / Worker | Yes | `INFO` (structured JSON logs with `request_id` & `organization_id`) |
| `DATABASE_URL` | API / Worker / Beat | Yes | Neon pooled Postgres URL |
| `DATABASE_URL_UNPOOLED` | API (`preDeploy`) | Yes | Neon direct Postgres URL for Alembic migrations |
| `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` | API / Worker / Beat | Yes | Auto-wired from `gtmflow-redis` in `render.yaml` |
| `CORS_ORIGINS` | API | Yes | JSON list of trusted Vercel origins, e.g. `["https://app.gtmflow.io"]` (never `*`) |
| `CREDENTIALS_ENCRYPTION_KEY` | API / Worker | Yes | High-entropy secret for Fernet CRM credential encryption |
| `RATE_LIMIT_PER_MINUTE` | API | No | Sliding-window limit per IP (default `120`) |
| `CLERK_SECRET_KEY`, `CLERK_JWKS_URL`, `CLERK_ISSUER` | API | Yes | Clerk server-side JWT verification |
| `AI_PROVIDER`, `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | API / Worker | Yes | Claude AI research (`claude-3-7-sonnet-latest`) |
| `HUBSPOT_CLIENT_ID`, `HUBSPOT_CLIENT_SECRET`, `HUBSPOT_REDIRECT_URI` | API / Worker | Optional | HubSpot OAuth integration |
| `RESEND_API_KEY`, `RESEND_FROM_EMAIL` | API / Worker | Optional | Transactional approval email alerts |
| `CLERK_WEBHOOK_SECRET`, `HUBSPOT_WEBHOOK_SECRET`, `RESEND_WEBHOOK_SECRET` | API | Optional | Cryptographic webhook signature secrets |
| `VITE_API_BASE_URL`, `VITE_CLERK_PUBLISHABLE_KEY` | Vercel Frontend | Yes | Public frontend API base URL & Clerk publishable key |

---

## 3. Database Migration Instructions

1. Always run migrations against the **direct (unpooled)** Neon URL (`DATABASE_URL_UNPOOLED`):
   ```bash
   cd backend
   alembic upgrade head
   ```
2. On Render, `preDeployCommand: alembic upgrade head` runs automatically before routing traffic to a new `gtmflow-api` deploy.
3. To seed the isolated fictional public demo workspace (`is_demo=True`), run once from Render Shell:
   ```bash
   python -m scripts.seed_demo
   ```

---

## 4. Worker Operations & Monitoring

See [docs/WORKERS.md](file:///d:/Founding-Projects/gtmflow/docs/WORKERS.md) and [docs/MONITORING.md](file:///d:/Founding-Projects/gtmflow/docs/MONITORING.md) for full details:
- **Worker Health**: `GET /api/v1/workers/health`
- **API Readiness**: `GET /api/v1/health/ready` (checks PostgreSQL + Redis)
- **Dead-Letter Replay**: `GET /api/v1/jobs?status=dead_letter` and `POST /api/v1/jobs/{job_id}/retry`

---

## 5. Backup & Recovery Strategy

- **Neon PostgreSQL**: Neon provides continuous WAL-based Point-in-Time Recovery (PITR) and instant copy-on-write branching (`neon branches create --name recovery-check --parent production`) to inspect or restore prior states without downtime.
- **Redis**: Configured with `maxmemoryPolicy: noeviction` so queued Celery tasks are never silently dropped. All critical jobs and transactional outbox events are also persisted in PostgreSQL (`background_jobs`, `outbox_events`) for deterministic recovery and manual retry.

---

## 6. Troubleshooting Guide

- **401 / CORS Errors from Vercel**: Verify `CORS_ORIGINS` on Render is a valid JSON array containing your exact `https://...` Vercel domain (no trailing slash) and `CLERK_JWKS_URL` / `CLERK_ISSUER` match your Clerk instance.
- **Alembic Fails on Pooled URL**: Ensure `DATABASE_URL_UNPOOLED` is set to Neon's direct endpoint (without `-pooler`).
- **HubSpot OAuth Redirect Mismatch**: Ensure `HUBSPOT_REDIRECT_URI` matches `https://<your-vercel-domain>/integrations` in both Render and your HubSpot App settings.
- **Stuck Jobs After Worker Restart**: Tasks use `task_acks_late=True` and `visibility_timeout=3600`; inspect `GET /api/v1/jobs` or `celery inspect active`.

---

## 7. Production Readiness Checklist

- [ ] No secrets committed to Git (`.env` and `.env.local` ignored by `.gitignore`)
- [ ] `APP_ENV=production`, `DEBUG=false`, and `CORS_ORIGINS` restricted to trusted Vercel HTTPS origins
- [ ] `CREDENTIALS_ENCRYPTION_KEY` generated uniquely for production
- [ ] Neon `DATABASE_URL` (pooled) and `DATABASE_URL_UNPOOLED` (direct) configured
- [ ] `alembic upgrade head` applied cleanly to production branch
- [ ] Clerk production keys (`pk_live_*`, `CLERK_JWKS_URL`, `CLERK_ISSUER`) configured
- [ ] Webhook signing secrets configured and verified (`401` on invalid signature)
- [ ] `/api/v1/health/ready` returns `200` (`database: connected`, `redis: connected`)
- [ ] GitHub Actions CI (`backend-ci` and `frontend-ci`) passing on `main`
