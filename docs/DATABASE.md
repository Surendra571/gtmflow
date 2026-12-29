# GTMFlow — Database Design

## 1. Database Engine & Conventions

- **Engine**: PostgreSQL (hosted on **Neon**).
- **ORM**: SQLAlchemy 2.0 (Typed `Mapped[]` / `mapped_column()`).
- **Migrations**: Alembic (linear migration history in `backend/alembic/versions/`).
- **Primary Keys**: `UUID` (`uuid.uuid4`), generated application-side or `gen_random_uuid()`.
- **Timestamps**: `created_at` and `updated_at` in UTC (`TIMESTAMP WITH TIME ZONE`).
- **Tenant Isolation Rule**: **Every tenant-owned table has a non-null `organization_id` (`UUID`, indexed, `ON DELETE CASCADE` to `organizations.id`).**

---

## 2. Entity Relationship Overview

```
organizations (1) ──< (N) organization_memberships >── (1) users
      │
      ├──< icp_profiles
      ├──< import_batches ──< companies ──< contacts
      │                          │
      │                          ├──< deduplication_matches
      │                          ├──< ai_research_reports ──< buying_signals
      │                          ├──< approval_decisions
      │                          └──< crm_sync_logs >── crm_integrations
      ├──< background_jobs
      └──< audit_logs
```

---

## 3. Table Specifications

### 3.1 `organizations`
Root tenant entity.
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | PK | Internal tenant ID |
| `clerk_org_id` | `VARCHAR(128)` | UNIQUE, NULLABLE | Null only for the isolated public demo org |
| `name` | `VARCHAR(255)` | NOT NULL | Display name |
| `slug` | `VARCHAR(128)` | UNIQUE, NOT NULL | URL-safe slug |
| `is_demo` | `BOOLEAN` | NOT NULL, DEFAULT `false` | `true` only for fictional public demo org |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | |

### 3.2 `users`
Synced from Clerk JWT / webhooks.
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | PK | |
| `clerk_user_id` | `VARCHAR(128)` | UNIQUE, NOT NULL | Clerk `sub` claim |
| `email` | `VARCHAR(320)` | NOT NULL | |
| `full_name` | `VARCHAR(255)` | NULLABLE | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | |

### 3.3 `organization_memberships`
Maps users to organizations with RBAC roles.
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | PK | |
| `organization_id` | `UUID` | FK -> `organizations.id`, NOT NULL, IDX | |
| `user_id` | `UUID` | FK -> `users.id`, NOT NULL, IDX | |
| `role` | `VARCHAR(32)` | NOT NULL | `admin`, `operator`, `viewer` |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
- **Unique Constraint**: `(organization_id, user_id)`

### 3.4 `icp_profiles`
Tenant-configured deterministic ICP scoring rules.
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | PK | |
| `organization_id` | `UUID` | FK -> `organizations.id`, NOT NULL, IDX | |
| `name` | `VARCHAR(255)` | NOT NULL | e.g., "Core Mid-Market SaaS" |
| `is_active` | `BOOLEAN` | NOT NULL, DEFAULT `true` | |
| `rules_json` | `JSONB` | NOT NULL | Target industries, employee min/max, countries, keywords, exclusions |
| `weights_json` | `JSONB` | NOT NULL | Point weights per criterion (summing to 100) |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | |

### 3.5 `import_batches`
Tracks CSV/XLSX uploads stored in Cloudflare R2.
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | PK | |
| `organization_id` | `UUID` | FK -> `organizations.id`, NOT NULL, IDX | |
| `uploaded_by_user_id` | `UUID` | FK -> `users.id`, NULLABLE | |
| `filename` | `VARCHAR(512)` | NOT NULL | Original filename |
| `r2_object_key` | `VARCHAR(1024)` | NOT NULL | `{org_id}/imports/{batch_id}/{filename}` |
| `status` | `VARCHAR(32)` | NOT NULL | `uploaded`, `mapped`, `processing`, `completed`, `failed` |
| `total_rows` | `INTEGER` | NOT NULL, DEFAULT `0` | |
| `processed_rows` | `INTEGER` | NOT NULL, DEFAULT `0` | |
| `duplicate_rows` | `INTEGER` | NOT NULL, DEFAULT `0` | |
| `error_rows` | `INTEGER` | NOT NULL, DEFAULT `0` | |
| `column_mapping_json` | `JSONB` | NULLABLE | Source column -> GTMFlow field mapping |
| `error_summary_json` | `JSONB` | NULLABLE | Row-level validation errors |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
| `completed_at` | `TIMESTAMPTZ` | NULLABLE | |

### 3.6 `companies`
Core prospect account entity.
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | PK | |
| `organization_id` | `UUID` | FK -> `organizations.id`, NOT NULL, IDX | |
| `import_batch_id` | `UUID` | FK -> `import_batches.id`, NULLABLE | Null if manually created |
| `name` | `VARCHAR(255)` | NOT NULL | Raw/display company name |
| `normalized_name` | `VARCHAR(255)` | NOT NULL, IDX | Lowercased, suffix-stripped |
| `domain` | `VARCHAR(255)` | NULLABLE | Raw domain |
| `normalized_domain` | `VARCHAR(255)` | NULLABLE, IDX | Canonical domain (e.g., `acme.com`) |
| `website_url` | `VARCHAR(512)` | NULLABLE | |
| `industry` | `VARCHAR(255)` | NULLABLE | |
| `employee_count` | `INTEGER` | NULLABLE | |
| `employee_range` | `VARCHAR(64)` | NULLABLE | e.g., `51-200` |
| `annual_revenue_range` | `VARCHAR(64)` | NULLABLE | |
| `hq_country` | `VARCHAR(128)` | NULLABLE | |
| `hq_city` | `VARCHAR(128)` | NULLABLE | |
| `description` | `TEXT` | NULLABLE | |
| `enrichment_status` | `VARCHAR(32)` | NOT NULL, DEFAULT `pending` | `pending`, `running`, `completed`, `failed` |
| `enrichment_data_json` | `JSONB` | NULLABLE | Structured firmographic payload |
| `icp_score` | `INTEGER` | NULLABLE | Deterministic score `0..100` |
| `icp_tier` | `VARCHAR(8)` | NULLABLE | `A`, `B`, `C`, `D` |
| `icp_breakdown_json` | `JSONB` | NULLABLE | Per-rule deterministic explanation |
| `approval_status` | `VARCHAR(32)` | NOT NULL, DEFAULT `pending_review` | `pending_review`, `approved`, `rejected` |
| `approved_by_user_id` | `UUID` | FK -> `users.id`, NULLABLE | |
| `approved_at` | `TIMESTAMPTZ` | NULLABLE | |
| `rejection_reason` | `TEXT` | NULLABLE | |
| `hubspot_company_id` | `VARCHAR(64)` | NULLABLE | Populated on successful sync |
| `sync_status` | `VARCHAR(32)` | NOT NULL, DEFAULT `not_synced` | `not_synced`, `queued`, `synced`, `failed` |
| `last_synced_at` | `TIMESTAMPTZ` | NULLABLE | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | |
- **Indexes**:
  - `(organization_id, normalized_domain)`
  - `(organization_id, approval_status, icp_score DESC)`
  - `(organization_id, sync_status)`

### 3.7 `contacts`
Prospect contacts belonging to a company.
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | PK | |
| `organization_id` | `UUID` | FK -> `organizations.id`, NOT NULL, IDX | |
| `company_id` | `UUID` | FK -> `companies.id`, NOT NULL, IDX | |
| `import_batch_id` | `UUID` | FK -> `import_batches.id`, NULLABLE | |
| `first_name` | `VARCHAR(128)` | NULLABLE | |
| `last_name` | `VARCHAR(128)` | NULLABLE | |
| `email` | `VARCHAR(320)` | NULLABLE | |
| `normalized_email` | `VARCHAR(320)` | NULLABLE, IDX | Lowercased, trimmed |
| `title` | `VARCHAR(255)` | NULLABLE | |
| `phone` | `VARCHAR(64)` | NULLABLE | |
| `linkedin_url` | `VARCHAR(512)` | NULLABLE | |
| `is_primary` | `BOOLEAN` | NOT NULL, DEFAULT `false` | |
| `hubspot_contact_id` | `VARCHAR(64)` | NULLABLE | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | |

### 3.8 `deduplication_matches`
Tracks potential duplicate company pairs for human review/merge.
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | PK | |
| `organization_id` | `UUID` | FK -> `organizations.id`, NOT NULL, IDX | |
| `source_company_id` | `UUID` | FK -> `companies.id`, NOT NULL | |
| `matched_company_id` | `UUID` | FK -> `companies.id`, NOT NULL | |
| `match_type` | `VARCHAR(64)` | NOT NULL | `exact_domain`, `normalized_name` |
| `confidence` | `FLOAT` | NOT NULL | `0.0..1.0` |
| `status` | `VARCHAR(32)` | NOT NULL, DEFAULT `pending` | `pending`, `merged`, `dismissed` |
| `resolved_by_user_id` | `UUID` | FK -> `users.id`, NULLABLE | |
| `resolved_at` | `TIMESTAMPTZ` | NULLABLE | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |

### 3.9 `ai_research_reports`
Stores Pydantic-validated xAI Grok research outputs.
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | PK | |
| `organization_id` | `UUID` | FK -> `organizations.id`, NOT NULL, IDX | |
| `company_id` | `UUID` | FK -> `companies.id`, NOT NULL, IDX | |
| `model_name` | `VARCHAR(128)` | NOT NULL | e.g., `grok-3` |
| `prompt_version` | `VARCHAR(32)` | NOT NULL | |
| `executive_summary` | `TEXT` | NULLABLE | |
| `business_model` | `TEXT` | NULLABLE | |
| `target_customers` | `TEXT` | NULLABLE | |
| `pain_points_json` | `JSONB` | NULLABLE | List of strings |
| `outreach_hooks_json` | `JSONB` | NULLABLE | List of strings |
| `raw_structured_json` | `JSONB` | NULLABLE | Full validated Pydantic payload |
| `status` | `VARCHAR(32)` | NOT NULL | `completed`, `failed` |
| `error_message` | `TEXT` | NULLABLE | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |

### 3.10 `buying_signals`
Structured buying signals extracted from AI research.
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | PK | |
| `organization_id` | `UUID` | FK -> `organizations.id`, NOT NULL, IDX | |
| `company_id` | `UUID` | FK -> `companies.id`, NOT NULL, IDX | |
| `research_report_id` | `UUID` | FK -> `ai_research_reports.id`, NOT NULL | |
| `signal_type` | `VARCHAR(64)` | NOT NULL | `hiring`, `funding`, `expansion`, `tech_adoption`, `leadership_change`, `other` |
| `title` | `VARCHAR(255)` | NOT NULL | |
| `summary` | `TEXT` | NOT NULL | |
| `confidence` | `VARCHAR(16)` | NOT NULL | `high`, `medium`, `low` |
| `evidence_snippet` | `TEXT` | NULLABLE | |
| `source_url` | `VARCHAR(1024)` | NULLABLE | |
| `detected_at` | `TIMESTAMPTZ` | NULLABLE | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |

### 3.11 `approval_decisions`
Immutable audit log of human approval/rejection actions.
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | PK | |
| `organization_id` | `UUID` | FK -> `organizations.id`, NOT NULL, IDX | |
| `company_id` | `UUID` | FK -> `companies.id`, NOT NULL, IDX | |
| `decided_by_user_id` | `UUID` | FK -> `users.id`, NOT NULL | Human operator only |
| `decision` | `VARCHAR(32)` | NOT NULL | `approved`, `rejected`, `reopened` |
| `notes` | `TEXT` | NULLABLE | |
| `snapshot_json` | `JSONB` | NOT NULL | Snapshot of company + ICP score at decision time |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |

### 3.12 `crm_integrations`
Per-tenant CRM configuration (HubSpot).
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | PK | |
| `organization_id` | `UUID` | FK -> `organizations.id`, NOT NULL, IDX | |
| `provider` | `VARCHAR(32)` | NOT NULL | `hubspot` |
| `encrypted_credentials` | `TEXT` | NOT NULL | Fernet/AES-GCM encrypted token JSON |
| `portal_id` | `VARCHAR(64)` | NULLABLE | HubSpot portal ID |
| `field_mappings_json` | `JSONB` | NOT NULL | GTMFlow -> HubSpot property mappings |
| `is_active` | `BOOLEAN` | NOT NULL, DEFAULT `true` | |
| `last_verified_at` | `TIMESTAMPTZ` | NULLABLE | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | |
- **Unique Constraint**: `(organization_id, provider)`

### 3.13 `crm_sync_logs`
Detailed log of every HubSpot sync attempt.
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | PK | |
| `organization_id` | `UUID` | FK -> `organizations.id`, NOT NULL, IDX | |
| `company_id` | `UUID` | FK -> `companies.id`, NOT NULL, IDX | |
| `integration_id` | `UUID` | FK -> `crm_integrations.id`, NOT NULL | |
| `action` | `VARCHAR(32)` | NOT NULL | `create_company`, `update_company`, `upsert_contact` |
| `status` | `VARCHAR(32)` | NOT NULL | `success`, `failed` |
| `request_payload_json` | `JSONB` | NULLABLE | Redacted of secrets |
| `response_payload_json` | `JSONB` | NULLABLE | |
| `error_message` | `TEXT` | NULLABLE | |
| `attempt_number` | `INTEGER` | NOT NULL, DEFAULT `1` | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |

### 3.14 `background_jobs`
Tracks Celery task state for UI visibility.
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | PK | |
| `organization_id` | `UUID` | FK -> `organizations.id`, NOT NULL, IDX | |
| `celery_task_id` | `VARCHAR(128)` | UNIQUE, NOT NULL | |
| `job_type` | `VARCHAR(64)` | NOT NULL | `import_parse`, `enrich`, `ai_research`, `hubspot_sync`, `recalc_icp` |
| `target_type` | `VARCHAR(64)` | NULLABLE | `import_batch`, `company` |
| `target_id` | `UUID` | NULLABLE | |
| `status` | `VARCHAR(32)` | NOT NULL | `queued`, `running`, `succeeded`, `failed` |
| `progress` | `INTEGER` | NOT NULL, DEFAULT `0` | `0..100` |
| `error_message` | `TEXT` | NULLABLE | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
| `started_at` | `TIMESTAMPTZ` | NULLABLE | |
| `finished_at` | `TIMESTAMPTZ` | NULLABLE | |

### 3.15 `audit_logs`
Security and compliance audit trail.
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | PK | |
| `organization_id` | `UUID` | FK -> `organizations.id`, NOT NULL, IDX | |
| `actor_user_id` | `UUID` | FK -> `users.id`, NULLABLE | Null for system tasks |
| `actor_type` | `VARCHAR(32)` | NOT NULL | `user`, `system`, `demo` |
| `action` | `VARCHAR(128)` | NOT NULL | e.g., `crm.sync_triggered`, `icp.profile_updated` |
| `resource_type` | `VARCHAR(64)` | NOT NULL | |
| `resource_id` | `UUID` | NULLABLE | |
| `metadata_json` | `JSONB` | NULLABLE | |
| `ip_address` | `VARCHAR(64)` | NULLABLE | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
