# GTMFlow — API Specification & Conventions

## 1. General Conventions

- **Base Path**: `/api/v1`
- **Format**: JSON (`application/json`), UTF-8, `multipart/form-data` for file uploads.
- **Naming**: `snake_case` for all JSON request/response fields and query parameters.
- **IDs**: UUIDv4 strings.
- **Timestamps**: ISO 8601 UTC (`2026-12-29T06:55:00Z`).
- **Authentication**:
  - Real tenants: `Authorization: Bearer <clerk_jwt>`
  - Public Demo Mode: `X-Demo-Mode: true` (resolves strictly to the isolated `is_demo = true` organization; all mutating methods `POST`, `PUT`, `PATCH`, `DELETE` return `403 Forbidden` with `code: "DEMO_READ_ONLY"`).
- **Pagination**:
  - Query params: `page` (default `1`), `page_size` (default `25`, max `100`).
  - Response envelope for lists:
    ```json
    {
      "items": [...],
      "total": 142,
      "page": 1,
      "page_size": 25,
      "total_pages": 6
    }
    ```
- **Error Envelope**:
  ```json
  {
    "error": {
      "code": "APPROVAL_REQUIRED",
      "message": "Company must be approved before syncing to HubSpot.",
      "details": null,
      "request_id": "req_01J..."
    }
  }
  ```

---

## 2. Endpoint Inventory

### 2.1 Health & Context
| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/api/v1/health` | Public | Liveness check (DB + Redis ping status) |
| `GET` | `/api/v1/me` | Clerk or Demo | Returns current user, organization, role, and `is_demo` flag |

### 2.2 Organizations & ICP Profiles (`/tenants`)
| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/api/v1/organization` | `viewer+` | Get current organization details & summary stats |
| `PATCH` | `/api/v1/organization` | `admin` | Update organization name/settings |
| `GET` | `/api/v1/icp-profiles` | `viewer+` | List ICP profiles for the organization |
| `POST` | `/api/v1/icp-profiles` | `admin` | Create a new deterministic ICP scoring profile |
| `PATCH` | `/api/v1/icp-profiles/{id}` | `admin` | Update rules/weights; optionally triggers `icp.recalculate_org_scores` |
| `POST` | `/api/v1/icp-profiles/{id}/recalculate` | `operator+` | Enqueue full deterministic re-scoring for org companies |

### 2.3 Imports (`/imports`)
| Method | Path | Role | Description |
|---|---|---|---|
| `POST` | `/api/v1/imports/upload` | `operator+` | Upload CSV/XLSX to R2; returns `batch_id` and detected header columns + sample rows |
| `POST` | `/api/v1/imports/{batch_id}/confirm` | `operator+` | Submit `column_mapping_json` and enqueue `imports.process_batch` Celery job |
| `GET` | `/api/v1/imports` | `viewer+` | List import batches with row counts and status |
| `GET` | `/api/v1/imports/{batch_id}` | `viewer+` | Get import batch detail & error summary |

### 2.4 Prospects & Deduplication (`/prospects`)
| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/api/v1/companies` | `viewer+` | List companies; filters: `icp_tier`, `approval_status`, `sync_status`, `enrichment_status`, `search`, `import_batch_id` |
| `POST` | `/api/v1/companies` | `operator+` | Manually create a company (runs normalization + deterministic ICP scoring) |
| `GET` | `/api/v1/companies/{id}` | `viewer+` | Full company detail: normalized fields, contacts, ICP breakdown, latest AI research, buying signals, sync status |
| `PATCH` | `/api/v1/companies/{id}` | `operator+` | Edit company fields (re-normalizes & re-runs deterministic ICP score) |
| `POST` | `/api/v1/companies/{id}/contacts` | `operator+` | Add a contact to a company |
| `GET` | `/api/v1/deduplication/matches` | `viewer+` | List pending duplicate company candidates |
| `POST` | `/api/v1/deduplication/matches/{id}/resolve` | `operator+` | Resolve duplicate (`action: "merge" | "dismiss"`) |

### 2.5 Enrichment & AI Research (`/enrichment`, `/research`)
| Method | Path | Role | Description |
|---|---|---|---|
| `POST` | `/api/v1/companies/{id}/enrich` | `operator+` | Enqueue `enrichment.enrich_company` |
| `POST` | `/api/v1/companies/batch-enrich` | `operator+` | Enqueue enrichment for a list of `company_ids` |
| `POST` | `/api/v1/companies/{id}/research` | `operator+` | Enqueue `research.run_company_research` (xAI Grok + Pydantic) |
| `POST` | `/api/v1/companies/batch-research` | `operator+` | Enqueue AI research for a list of `company_ids` |
| `GET` | `/api/v1/companies/{id}/research` | `viewer+` | Get AI research reports and buying signals for a company |

### 2.6 Human Approval Gate (`/approvals`)
| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/api/v1/approvals/queue` | `viewer+` | List companies in `pending_review` ordered by `icp_score DESC` |
| `POST` | `/api/v1/companies/{id}/approve` | `operator+` | Human approves company for CRM sync; writes `approval_decisions` |
| `POST` | `/api/v1/companies/{id}/reject` | `operator+` | Human rejects company with optional `reason`; writes `approval_decisions` |
| `POST` | `/api/v1/approvals/batch-decision` | `operator+` | Batch approve or reject `company_ids` by human operator |
| `GET` | `/api/v1/companies/{id}/approval-history` | `viewer+` | View immutable `approval_decisions` audit trail |

### 2.7 HubSpot CRM Sync (`/crm-sync`)
| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/api/v1/integrations/hubspot` | `admin` | Get HubSpot connection status (never returns raw token) & field mappings |
| `PUT` | `/api/v1/integrations/hubspot` | `admin` | Save/update encrypted HubSpot token & mappings; verifies live connection |
| `POST` | `/api/v1/integrations/hubspot/verify` | `admin` | Test live HubSpot API connectivity |
| `POST` | `/api/v1/crm-sync/sync` | `operator+` | Enqueue HubSpot sync for `company_ids`; **rejects any unapproved company (`422`)** |
| `GET` | `/api/v1/crm-sync/logs` | `viewer+` | Paginated `crm_sync_logs` with status and error details |

### 2.8 Background Jobs & Audit (`/jobs`, `/audit`)
| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/api/v1/jobs` | `viewer+` | List recent background jobs for the organization |
| `GET` | `/api/v1/jobs/{job_id}` | `viewer+` | Poll single job status and progress |
| `GET` | `/api/v1/audit-logs` | `admin` | Paginated security & action audit logs |
