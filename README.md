# GTMFlow

**AI-Powered GTM Operations & Sales Automation Platform**

GTMFlow is a full-stack, multi-tenant B2B SaaS platform that automates prospect ingestion, data normalization, deduplication, enrichment, deterministic Ideal Customer Profile (ICP) scoring, AI-assisted company research, human-in-the-loop approvals, and HubSpot CRM synchronization.

---

## End-to-End Business Workflow

```mermaid
flowchart LR
    A["CSV Import"] --> B["Validation & Normalization"]
    B --> C["Deduplication"]
    C --> D["Enrichment"]
    D --> E["Deterministic ICP Scoring"]
    E --> F["AI Company Research"]
    F --> G["Human Approval Inbox"]
    G -->|Approved| H["HubSpot CRM Sync"]
    G -->|Rejected / Changes| F
    H --> I["Activity Timeline & Audit Log"]
```

1. **Ingest & Validate**: Upload Accounts/Contacts CSVs with column mapping, row-level validation, partial success, and downloadable error reports.
2. **Normalize & Deduplicate**: Standardize domains, company names, emails, phones, and job titles; auto-merge safe exact matches and queue fuzzy matches for human review.
3. **Enrich with Provenance**: Fetch company and contact attributes via a provider abstraction while preserving original imported values, source URLs, and timestamps.
4. **Deterministic ICP Scoring**: Score accounts (`0–100`) using transparent, configurable Python business rules—never an LLM—with full positive/negative rule explanations.
5. **AI Company Research**: Generate Pydantic-validated company overviews, pain points, buying signals, and outreach angles with prompt-injection defenses and strict separation of verified facts vs. hypotheses.
6. **Human-in-the-Loop Approval**: Authorized workspace members review AI research, evidence, and proposed CRM changes before anything can sync.
7. **HubSpot Sync & Observability**: Sync approved records idempotently to HubSpot while recording every action in the real-time Activity Center and immutable Audit Logs.

---

## System Architecture

GTMFlow is built as a **Modular Monolith** (FastAPI + SQLAlchemy 2.0) paired with a separate **Celery Worker** for asynchronous pipelines, **PostgreSQL** (Neon in production, Postgres 16 in Docker), **Redis** for task queuing, and a **React + TypeScript + Vite** frontend.

```mermaid
flowchart TB
    subgraph Client["Frontend (Vercel / Vite)"]
        UI["React 18 + TypeScript + Tailwind + shadcn/ui"]
    end

    subgraph Auth["Authentication"]
        Clerk["Clerk JWT & Organizations"]
    end

    subgraph Backend["Backend Modular Monolith (Render)"]
        API["FastAPI (/api/v1)"]
        Modules["Domain Modules: accounts, contacts, ingestion, normalization, deduplication, enrichment, scoring, research, approvals, automation, crm, audit, jobs, webhooks, demo"]
        API --> Modules
    end

    subgraph Async["Background Processing"]
        Redis["Redis (Broker & Result Backend)"]
        Worker["Celery Worker"]
        Redis --> Worker
    end

    subgraph Data["Persistence"]
        PG["PostgreSQL (Neon / Local Postgres 16)"]
    end

    subgraph External["External Integrations"]
        AI["AI Research API (Anthropic Claude)"]
        HS["HubSpot CRM (OAuth 2.0)"]
        Resend["Resend Email"]
    end

    UI <-->|HTTPS + Bearer JWT| API
    UI <--> Clerk
    Clerk -.->|JWKS Verification| API
    Modules <--> PG
    Modules -->|Enqueue Tasks| Redis
    Worker <--> PG
    Worker <--> AI
    Worker <--> HS
    Worker <--> Resend
```

### Core Engineering Principles
- **Strict Tenant Isolation**: Every tenant-owned table includes `organization_id`, resolved server-side from verified Clerk authentication context—never trusted from client input alone.
- **Role-Based Access Control (RBAC)**: Enforced across `Administrator`, `GTM Operations Manager`, and `Sales Representative` roles.
- **Human-in-the-Loop Safety**: AI never auto-approves records or writes directly to HubSpot; all CRM mutations require explicit human approval.
- **Deterministic Scoring**: Numeric ICP scores are computed exclusively by deterministic Python rules (`0–100`) with explainable rule contributions.
- **Isolated Public Demo Mode**: Visitors can explore read-only fictional B2B workspaces without signing in, completely isolated from real customer tenants and live paid APIs.

---

## Tech Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React, TypeScript, Vite, Tailwind CSS, shadcn/ui, Lucide Icons, Vitest, React Testing Library |
| **Backend** | Python 3.12+, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic, Pytest, HTTPX, Ruff |
| **Background Jobs** | Celery, Redis |
| **Database** | PostgreSQL 16 (Local Docker) / Neon PostgreSQL (Hosted) |
| **Auth & Integrations** | Clerk (Auth & Orgs), Anthropic Claude (AI Research), HubSpot (OAuth CRM), Resend (Email) |
| **Deployment** | Vercel (Frontend), Render (FastAPI API & Celery Worker), Docker / Docker Compose |

---

## Repository Structure

```text
gtmflow/
├── backend/
│   ├── alembic/                 # Database migrations (0001–0004)
│   ├── app/
│   │   ├── core/                # Config, security, logging, rate limits, middleware
│   │   ├── database/            # SQLAlchemy session, base models, tenant helpers
│   │   ├── integrations/        # Anthropic/xAI, HubSpot, Resend adapters
│   │   ├── modules/             # Domain modules (accounts, contacts, ingestion,
│   │   │                        # normalization, deduplication, enrichment, scoring,
│   │   │                        # research, approvals, automation, crm, jobs,
│   │   │                        # webhooks, audit, auth, organizations, demo)
│   │   ├── workers/             # Celery app & async task definitions
│   │   └── main.py              # FastAPI application factory (/api/v1)
│   ├── scripts/                 # Demo seeding & operational scripts
│   ├── tests/                   # Unit & integration test suite
│   ├── Dockerfile               # Production backend image
│   └── Dockerfile.dev           # Local dev image with reload
├── frontend/
│   ├── src/
│   │   ├── app/                 # Router, auth session context, app tests
│   │   ├── components/          # Reusable warm-orange design system primitives
│   │   ├── features/            # Dashboard charts, activity, approvals, automation panels
│   │   ├── layouts/             # Fixed sidebar + topbar application shell
│   │   ├── pages/               # All 13 application routes
│   │   ├── services/            # Centralized typed API client & endpoints
│   │   └── types/               # TypeScript domain & API interfaces
│   ├── Dockerfile               # Production Nginx SPA image
│   └── Dockerfile.dev           # Local Vite dev image
├── docs/                        # Architecture, PRD, Database, Security, Audit docs
├── docker-compose.yml           # Local full-stack orchestration
└── .env.example                 # Environment variable template
```

---

## Getting Started

### Option 1: Docker Compose (Recommended)

Docker Compose starts `postgres`, `redis`, `backend` (FastAPI with `--reload`), `worker` (Celery), and `frontend` (Vite dev server with HMR).

1. **Configure environment variables**
   ```bash
   cp .env.example .env
   ```
   > Local PostgreSQL and Redis defaults work out of the box. Add Clerk, AI, HubSpot, or Resend keys as needed.

2. **Start all services**
   ```bash
   docker compose config
   docker compose up --build -d
   ```

3. **Verify endpoints**
   - **Frontend**: http://localhost:5173
   - **Backend Health**: http://localhost:8000/api/v1/health
   - **Backend Readiness (DB)**: http://localhost:8000/api/v1/health/ready
   - **OpenAPI Docs**: http://localhost:8000/api/v1/docs

4. **Stop services**
   ```bash
   docker compose down        # Keeps Postgres volume
   docker compose down -v     # Resets Postgres volume
   ```

---

### Option 2: Local Development (Without Docker)

#### Backend & Migrations
```bash
cd backend
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"

alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

#### Celery Worker (requires Redis running)
```bash
cd backend
celery -A app.workers.celery_app:celery_app worker --loglevel=info
```

#### Frontend
```bash
cd frontend
npm install
npm run dev
```

---

## Testing & Quality Checks

### Backend
```bash
cd backend
ruff format --check .
ruff check .
pytest
```

### Frontend
```bash
cd frontend
npm run lint
npm test
npm run build
```

---

## Documentation Index

| Document | Description |
|---|---|
| [PRD](docs/PRD.md) | Product requirements, roles, and functional scope |
| [Architecture](docs/ARCHITECTURE.md) | Modular monolith design, boundaries, and data flows |
| [Database](docs/DATABASE.md) | Entity relationships, tenant keys, and indexing strategy |
| [API](docs/API.md) | `/api/v1/` endpoint conventions and schemas |
| [Security](docs/SECURITY.md) | Clerk JWT verification, RBAC, tenant isolation, webhook signing |
| [Design System](docs/DESIGN_SYSTEM.md) | Warm orange UI tokens, typography, and component system |
| [Deployment](docs/DEPLOYMENT.md) | Vercel, Render, Neon, Redis, and CI/CD setup |
| [Workers](docs/WORKERS.md) | Celery retry policies, dead-letter handling, and monitoring |
| [Monitoring](docs/MONITORING.md) | Health/readiness checks, audit logs, and observability |
| [Final Audit](docs/FINAL_AUDIT.md) | Principal engineer review across 22 audit areas |
| [Known Limitations](docs/KNOWN_LIMITATIONS.md) | Current gaps and external credential prerequisites |
| [Production Readiness](docs/PRODUCTION_READINESS.md) | Honest status summary and pre-launch checklist |
