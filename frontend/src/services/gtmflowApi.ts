/**
 * Typed API service layer for GTMFlow backend (/api/v1/*).
 */

import { apiRequest } from "./apiClient";

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ApiAuthContext {
  token?: string | null;
  demoMode?: boolean;
  organizationId?: string | null;
}

function buildHeaders(ctx: ApiAuthContext): HeadersInit | undefined {
  if (!ctx.organizationId) return undefined;
  return { "X-Organization-Id": ctx.organizationId };
}

export interface AccountDto {
  id: string;
  organization_id: string;
  name: string;
  normalized_name: string;
  domain: string | null;
  normalized_domain: string | null;
  website_url: string | null;
  industry: string | null;
  employee_count: number | null;
  employee_range: string | null;
  hq_country: string | null;
  hq_city: string | null;
  description: string | null;
  qualification_status: string;
  enrichment_status: string;
  last_enriched_at: string | null;
  icp_score: number | null;
  icp_tier: string | null;
  approval_status: "pending_review" | "approved" | "rejected";
  sync_status: "not_synced" | "queued" | "synced" | "failed";
  created_at: string;
  updated_at: string;
}

export interface AccountCreatePayload {
  name: string;
  domain?: string;
  website_url?: string;
  industry?: string;
  employee_count?: number;
  hq_country?: string;
}

export interface ContactDto {
  id: string;
  organization_id: string;
  first_name: string | null;
  last_name: string | null;
  email: string | null;
  normalized_email: string | null;
  title: string | null;
  department: string | null;
  seniority: string | null;
  phone: string | null;
  linkedin_url: string | null;
  contact_status: string;
  account_id: string | null;
  account_name: string | null;
  created_at: string;
  updated_at: string;
}

export interface ContactCreatePayload {
  first_name?: string;
  last_name?: string;
  email?: string;
  title?: string;
  department?: string;
  seniority?: string;
  phone?: string;
  account_id?: string;
}

export const gtmflowApi = {
  listAccounts(
    params: {
      page?: number;
      page_size?: number;
      search?: string;
      industry?: string;
      country?: string;
      employee_range?: string;
      min_icp_score?: number;
      qualification_status?: string;
      sort_by?: string;
      sort_order?: "asc" | "desc";
    },
    ctx: ApiAuthContext
  ) {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== "all") {
        query.set(k, String(v));
      }
    });
    return apiRequest<PaginatedResponse<AccountDto>>(
      `/api/v1/accounts?${query.toString()}`,
      { ...ctx, headers: buildHeaders(ctx) }
    );
  },

  createAccount(payload: AccountCreatePayload, ctx: ApiAuthContext) {
    return apiRequest<AccountDto>("/api/v1/accounts", {
      method: "POST",
      body: payload,
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  archiveAccount(accountId: string, ctx: ApiAuthContext) {
    return apiRequest<void>(`/api/v1/accounts/${accountId}`, {
      method: "DELETE",
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  listContacts(
    params: {
      page?: number;
      page_size?: number;
      search?: string;
      seniority?: string;
      department?: string;
      contact_status?: string;
    },
    ctx: ApiAuthContext
  ) {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== "all") {
        query.set(k, String(v));
      }
    });
    return apiRequest<PaginatedResponse<ContactDto>>(
      `/api/v1/contacts?${query.toString()}`,
      { ...ctx, headers: buildHeaders(ctx) }
    );
  },

  createContact(payload: ContactCreatePayload, ctx: ApiAuthContext) {
    return apiRequest<ContactDto>("/api/v1/contacts", {
      method: "POST",
      body: payload,
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  archiveContact(contactId: string, ctx: ApiAuthContext) {
    return apiRequest<void>(`/api/v1/contacts/${contactId}`, {
      method: "DELETE",
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  listImports(params: { page?: number; page_size?: number }, ctx: ApiAuthContext) {
    const query = new URLSearchParams();
    if (params.page) query.set("page", String(params.page));
    if (params.page_size) query.set("page_size", String(params.page_size));
    return apiRequest<PaginatedResponse<ImportBatchDto>>(
      `/api/v1/imports?${query.toString()}`,
      { ...ctx, headers: buildHeaders(ctx) }
    );
  },

  uploadImportCsv(file: File, ctx: ApiAuthContext) {
    const formData = new FormData();
    formData.append("file", file);
    return apiRequest<ImportUploadDto>("/api/v1/imports/upload", {
      method: "POST",
      body: formData,
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  confirmImportBatch(
    batchId: string,
    payload: {
      import_type: "accounts" | "contacts" | "combined";
      column_mapping: Record<string, string>;
      duplicate_strategy: "skip" | "update" | "flag";
    },
    ctx: ApiAuthContext
  ) {
    return apiRequest<ImportBatchDto>(`/api/v1/imports/${batchId}/confirm`, {
      method: "POST",
      body: payload,
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  retryImportBatch(batchId: string, ctx: ApiAuthContext) {
    return apiRequest<ImportBatchDto>(`/api/v1/imports/${batchId}/retry`, {
      method: "POST",
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  downloadImportErrorsCsv(batchId: string, ctx: ApiAuthContext) {
    return apiRequest<string>(`/api/v1/imports/${batchId}/errors`, {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  scanDuplicates(fuzzyThreshold: number, ctx: ApiAuthContext) {
    return apiRequest<DuplicateMatchDto[]>("/api/v1/deduplication/scan", {
      method: "POST",
      body: { fuzzy_threshold: fuzzyThreshold },
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  listDuplicateMatches(status: string, ctx: ApiAuthContext) {
    return apiRequest<DuplicateMatchDto[]>(
      `/api/v1/deduplication/matches?status=${encodeURIComponent(status)}`,
      { ...ctx, headers: buildHeaders(ctx) }
    );
  },

  getDuplicateMatchDetail(matchId: string, ctx: ApiAuthContext) {
    return apiRequest<DuplicateMatchDetailDto>(`/api/v1/deduplication/matches/${matchId}`, {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  approveDuplicateMerge(matchId: string, primaryAccountId: string | undefined, ctx: ApiAuthContext) {
    return apiRequest<MergeHistoryDto>(`/api/v1/deduplication/matches/${matchId}/approve`, {
      method: "POST",
      body: { primary_account_id: primaryAccountId },
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  rejectDuplicateMatch(matchId: string, ctx: ApiAuthContext) {
    return apiRequest<DuplicateMatchDto>(`/api/v1/deduplication/matches/${matchId}/reject`, {
      method: "POST",
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  listMergeHistory(ctx: ApiAuthContext) {
    return apiRequest<MergeHistoryDto[]>("/api/v1/deduplication/merge-history", {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  triggerAccountEnrichment(accountId: string, ctx: ApiAuthContext) {
    return apiRequest<{ job_id: string; account_id: string; status: string }>(
      `/api/v1/enrichment/accounts/${accountId}`,
      {
        method: "POST",
        ...ctx,
        headers: buildHeaders(ctx),
      }
    );
  },

  getAccountEnrichmentHistory(accountId: string, ctx: ApiAuthContext) {
    return apiRequest<EnrichmentHistoryDto[]>(
      `/api/v1/enrichment/accounts/${accountId}/history`,
      {
        ...ctx,
        headers: buildHeaders(ctx),
      }
    );
  },

  listEnrichmentActivity(ctx: ApiAuthContext) {
    return apiRequest<ActivityTimelineDto[]>("/api/v1/enrichment/activity", {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  listIcpProfiles(ctx: ApiAuthContext) {
    return apiRequest<IcpProfileDto[]>("/api/v1/scoring/profiles", {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  createIcpProfile(
    payload: { name: string; description?: string; is_active?: boolean; seed_defaults?: boolean },
    ctx: ApiAuthContext
  ) {
    return apiRequest<IcpProfileDto>("/api/v1/scoring/profiles", {
      method: "POST",
      body: payload,
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  updateScoringRule(
    ruleId: string,
    payload: { weight?: number; is_enabled?: boolean },
    ctx: ApiAuthContext
  ) {
    return apiRequest<ScoringRuleDto>(`/api/v1/scoring/rules/${ruleId}`, {
      method: "PATCH",
      body: payload,
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  recalculateProfileScores(profileId: string, ctx: ApiAuthContext) {
    return apiRequest<{ recalculated_count: number }>(
      `/api/v1/scoring/profiles/${profileId}/recalculate`,
      {
        method: "POST",
        ...ctx,
        headers: buildHeaders(ctx),
      }
    );
  },

  getAccountScoreExplanation(accountId: string, ctx: ApiAuthContext) {
    return apiRequest<ScoreExplanationDto>(`/api/v1/scoring/accounts/${accountId}/explanation`, {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  triggerCompanyResearch(accountId: string, ctx: ApiAuthContext) {
    return apiRequest<{ job_id: string; account_id: string; status: string }>(
      `/api/v1/research/accounts/${accountId}`,
      {
        method: "POST",
        ...ctx,
        headers: buildHeaders(ctx),
      }
    );
  },

  listAccountResearchHistory(accountId: string, ctx: ApiAuthContext) {
    return apiRequest<ResearchHistoryDto[]>(
      `/api/v1/research/accounts/${accountId}/history`,
      {
        ...ctx,
        headers: buildHeaders(ctx),
      }
    );
  },

  getResearchDetail(researchId: string, ctx: ApiAuthContext) {
    return apiRequest<ResearchDetailDto>(`/api/v1/research/${researchId}`, {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  retryResearch(researchId: string, ctx: ApiAuthContext) {
    return apiRequest<{ job_id: string; account_id: string; status: string }>(
      `/api/v1/research/${researchId}/retry`,
      {
        method: "POST",
        ...ctx,
        headers: buildHeaders(ctx),
      }
    );
  },

  listActivityEvents(
    params: {
      event_type?: string;
      status?: string;
      search?: string;
      page?: number;
      page_size?: number;
    },
    ctx: ApiAuthContext
  ) {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== "all") {
        query.set(k, String(v));
      }
    });
    return apiRequest<PaginatedResponse<ActivityEventDto>>(
      `/api/v1/activity?${query.toString()}`,
      { ...ctx, headers: buildHeaders(ctx) }
    );
  },

  listApprovals(
    params: { status?: string; approval_type?: string; page?: number; page_size?: number },
    ctx: ApiAuthContext
  ) {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== "all") {
        query.set(k, String(v));
      }
    });
    return apiRequest<PaginatedResponse<ApprovalSummaryDto>>(
      `/api/v1/approvals?${query.toString()}`,
      { ...ctx, headers: buildHeaders(ctx) }
    );
  },

  getApprovalDetail(requestId: string, ctx: ApiAuthContext) {
    return apiRequest<ApprovalDetailDto>(`/api/v1/approvals/${requestId}`, {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  submitApprovalDecision(
    requestId: string,
    payload: { action: "approved" | "rejected" | "changes_requested" | "cancelled"; notes?: string },
    ctx: ApiAuthContext
  ) {
    return apiRequest<ApprovalSummaryDto>(`/api/v1/approvals/${requestId}/decision`, {
      method: "POST",
      body: payload,
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  listWorkflows(ctx: ApiAuthContext) {
    return apiRequest<WorkflowDto[]>("/api/v1/automations/workflows", {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  createWorkflow(
    payload: {
      name: string;
      trigger_type: string;
      conditions: { field: string; op: string; value: string | number }[];
      steps: { step_type: string }[];
    },
    ctx: ApiAuthContext
  ) {
    return apiRequest<WorkflowDto>("/api/v1/automations/workflows", {
      method: "POST",
      body: payload,
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  toggleWorkflowStatus(workflowId: string, active: boolean, ctx: ApiAuthContext) {
    return apiRequest<WorkflowDto>(
      `/api/v1/automations/workflows/${workflowId}/${active ? "resume" : "pause"}`,
      {
        method: "POST",
        ...ctx,
        headers: buildHeaders(ctx),
      }
    );
  },

  listAutomationExecutions(ctx: ApiAuthContext) {
    return apiRequest<AutomationExecutionDto[]>("/api/v1/automations/executions", {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  retryAutomationExecution(executionId: string, ctx: ApiAuthContext) {
    return apiRequest<AutomationExecutionDto>(
      `/api/v1/automations/executions/${executionId}/retry`,
      {
        method: "POST",
        ...ctx,
        headers: buildHeaders(ctx),
      }
    );
  },

  getHubSpotStatus(ctx: ApiAuthContext) {
    return apiRequest<HubSpotConnectionStatusDto>("/api/v1/integrations/hubspot", {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  getHubSpotOAuthAuthorizeUrl(ctx: ApiAuthContext) {
    return apiRequest<{ authorize_url: string; state: string }>(
      "/api/v1/integrations/hubspot/oauth/authorize",
      {
        ...ctx,
        headers: buildHeaders(ctx),
      }
    );
  },

  completeHubSpotOAuthCallback(
    payload: { code: string; state: string },
    ctx: ApiAuthContext
  ) {
    return apiRequest<HubSpotConnectionStatusDto>(
      "/api/v1/integrations/hubspot/oauth/callback",
      {
        method: "POST",
        ...ctx,
        headers: buildHeaders(ctx),
        body: JSON.stringify(payload),
      }
    );
  },

  connectHubSpotToken(
    payload: { access_token: string; portal_id?: string | null },
    ctx: ApiAuthContext
  ) {
    return apiRequest<HubSpotConnectionStatusDto>("/api/v1/integrations/hubspot/token", {
      method: "PUT",
      ...ctx,
      headers: buildHeaders(ctx),
      body: JSON.stringify(payload),
    });
  },

  listHubSpotProperties(objectType: "companies" | "contacts", ctx: ApiAuthContext) {
    return apiRequest<{ name: string; label: string }[]>(
      `/api/v1/integrations/hubspot/properties?object_type=${objectType}`,
      {
        ...ctx,
        headers: buildHeaders(ctx),
      }
    );
  },

  getHubSpotMappings(ctx: ApiAuthContext) {
    return apiRequest<HubSpotFieldMappingDto[]>("/api/v1/integrations/hubspot/mappings", {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  saveHubSpotMappings(mappings: HubSpotFieldMappingDto[], ctx: ApiAuthContext) {
    return apiRequest<HubSpotFieldMappingDto[]>("/api/v1/integrations/hubspot/mappings", {
      method: "PUT",
      ...ctx,
      headers: buildHeaders(ctx),
      body: JSON.stringify({ mappings }),
    });
  },

  triggerCrmSync(accountIds: string[], ctx: ApiAuthContext) {
    return apiRequest<{ queued_jobs: { account_id: string; job_id: string }[] }>(
      "/api/v1/crm-sync/sync",
      {
        method: "POST",
        ...ctx,
        headers: buildHeaders(ctx),
        body: JSON.stringify({ account_ids: accountIds }),
      }
    );
  },

  listCrmSyncLogs(ctx: ApiAuthContext) {
    return apiRequest<CrmSyncLogDto[]>("/api/v1/crm-sync/logs", {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  listBackgroundJobs(
    params: { status?: string; job_type?: string; page?: number; page_size?: number },
    ctx: ApiAuthContext
  ) {
    const qs = new URLSearchParams();
    if (params.status && params.status !== "all") qs.set("status", params.status);
    if (params.job_type) qs.set("job_type", params.job_type);
    if (params.page) qs.set("page", String(params.page));
    if (params.page_size) qs.set("page_size", String(params.page_size));
    const query = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<PaginatedResponse<BackgroundJobDto>>(`/api/v1/jobs${query}`, {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  getBackgroundJob(jobId: string, ctx: ApiAuthContext) {
    return apiRequest<BackgroundJobDto>(`/api/v1/jobs/${jobId}`, {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  retryBackgroundJob(jobId: string, ctx: ApiAuthContext) {
    return apiRequest<BackgroundJobDto>(`/api/v1/jobs/${jobId}/retry`, {
      method: "POST",
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  getWorkerHealth(ctx: ApiAuthContext) {
    return apiRequest<WorkerHealthDto>("/api/v1/workers/health", {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  listAuditLogs(
    params: { category?: string; search?: string; page?: number; page_size?: number },
    ctx: ApiAuthContext
  ) {
    const qs = new URLSearchParams();
    if (params.category && params.category !== "all") qs.set("category", params.category);
    if (params.search) qs.set("search", params.search);
    if (params.page) qs.set("page", String(params.page));
    if (params.page_size) qs.set("page_size", String(params.page_size));
    const query = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<PaginatedResponse<AuditLogDto>>(`/api/v1/audit-logs${query}`, {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  getMonitoringSummary(ctx: ApiAuthContext) {
    return apiRequest<MonitoringSummaryDto>("/api/v1/monitoring/summary", {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  createOrganization(payload: { name: string; slug?: string }, ctx: ApiAuthContext) {
    return apiRequest<OrganizationDto>("/api/v1/organizations", {
      method: "POST",
      ...ctx,
      headers: buildHeaders(ctx),
      body: JSON.stringify(payload),
    });
  },

  getCurrentOrganization(ctx: ApiAuthContext) {
    return apiRequest<OrganizationDto>("/api/v1/organizations/current", {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  updateCurrentOrganization(payload: { name: string }, ctx: ApiAuthContext) {
    return apiRequest<OrganizationDto>("/api/v1/organizations/current", {
      method: "PATCH",
      ...ctx,
      headers: buildHeaders(ctx),
      body: JSON.stringify(payload),
    });
  },

  listOrganizationMembers(ctx: ApiAuthContext) {
    return apiRequest<OrganizationMemberDto[]>("/api/v1/organizations/current/members", {
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },

  inviteOrganizationMember(
    payload: { email: string; full_name: string; role: string },
    ctx: ApiAuthContext
  ) {
    return apiRequest<OrganizationMemberDto>("/api/v1/organizations/current/invitations", {
      method: "POST",
      ...ctx,
      headers: buildHeaders(ctx),
      body: JSON.stringify(payload),
    });
  },

  updateOrganizationMemberRole(
    membershipId: string,
    payload: { role: string },
    ctx: ApiAuthContext
  ) {
    return apiRequest<OrganizationMemberDto>(
      `/api/v1/organizations/current/members/${membershipId}`,
      {
        method: "PATCH",
        ...ctx,
        headers: buildHeaders(ctx),
        body: JSON.stringify(payload),
      }
    );
  },

  removeOrganizationMember(membershipId: string, ctx: ApiAuthContext) {
    return apiRequest<void>(`/api/v1/organizations/current/members/${membershipId}`, {
      method: "DELETE",
      ...ctx,
      headers: buildHeaders(ctx),
    });
  },
};

export interface WorkflowDto {
  id: string;
  organization_id: string;
  name: string;
  trigger_type: string;
  conditions: { field: string; op: string; value: string | number }[];
  retry_policy: { max_retries: number; backoff_base_seconds: number };
  is_active: boolean;
  steps: { id: string; step_order: number; step_type: string; config_json: Record<string, unknown> }[];
  created_at: string;
}

export interface AutomationExecutionDto {
  id: string;
  workflow_id: string;
  workflow_name: string;
  account_id: string | null;
  account_name: string | null;
  status: string;
  step_results: {
    step_order: number;
    step_type: string;
    status: string;
    detail: string;
    executed_at: string;
  }[];
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface ApprovalSummaryDto {
  id: string;
  organization_id: string;
  account_id: string;
  account_name: string;
  account_domain: string | null;
  icp_score: number | null;
  icp_tier: string | null;
  approval_type: string;
  status: string;
  assigned_reviewer_id: string | null;
  assigned_reviewer_name: string | null;
  summary: string | null;
  crm_sync_eligible: boolean;
  created_at: string;
  updated_at: string;
}

export interface ApprovalDetailDto extends ApprovalSummaryDto {
  ai_research: {
    id: string;
    model_name: string;
    overview: string | null;
    business_model: string | null;
    pain_points: string[] | null;
    outreach_angle: string | null;
  } | null;
  sources: { title: string; url: string; snippet: string | null; source_type: string }[];
  buying_signals: {
    signal_type: string;
    title: string;
    confidence: string;
    evidence_snippet: string | null;
    source_url: string | null;
  }[];
  icp_explanation: {
    category?: string;
    contributions?: { rule_name: string; points_awarded: number; reason: string }[];
  } | null;
  proposed_changes: Record<string, unknown> | null;
  approved_snapshot_hash: string | null;
  history: {
    id: string;
    actor_user_id: string;
    actor_name: string | null;
    action: string;
    notes: string | null;
    created_at: string;
  }[];
}

export interface ActivityEventDto {
  id: string;
  organization_id: string;
  event_type: string;
  title: string;
  description: string;
  account_id: string | null;
  account_name: string | null;
  contact_id: string | null;
  actor_type: string;
  actor_id: string | null;
  job_id: string | null;
  status: string;
  metadata: Record<string, unknown> | null;
  created_at: string;
}

export interface ResearchHistoryDto {
  id: string;
  account_id: string;
  model_name: string;
  prompt_version: string;
  status: string;
  error_message: string | null;
  created_at: string;
}

export interface ResearchDetailDto {
  id: string;
  account_id: string;
  account_name: string;
  model_name: string;
  prompt_version: string;
  status: string;
  error_message: string | null;
  structured_output: {
    company_overview: string;
    business_model: string;
    target_customers: string;
    likely_operational_challenges: string[];
    potential_pain_points: string[];
    buying_signals: {
      signal_type: string;
      title: string;
      summary: string;
      confidence: "high" | "medium" | "low";
      evidence_snippet: string;
      source_url: string | null;
      is_verified_fact: boolean;
    }[];
    icp_alignment_explanation: string;
    suggested_outreach_angle: string;
    relevant_decision_maker_roles: string[];
    confidence_level: "high" | "medium" | "low";
    sources: { title: string; url: string; snippet: string | null; source_type: string }[];
    research_limitations: string[];
  } | null;
  token_usage: Record<string, number> | null;
  latency_ms: number | null;
  created_at: string;
}

export interface ScoringRuleDto {
  id: string;
  icp_profile_id: string;
  name: string;
  rule_type: string;
  config_json: Record<string, unknown>;
  weight: number;
  is_enabled: boolean;
}

export interface IcpProfileDto {
  id: string;
  organization_id: string;
  name: string;
  description: string | null;
  is_active: boolean;
  rules: ScoringRuleDto[];
}

export interface RuleContributionDto {
  rule_id: string;
  rule_name: string;
  rule_type: string;
  enabled: boolean;
  matched: boolean;
  weight: number;
  points_awarded: number;
  reason: string;
}

export interface LeadScoreDto {
  id: string;
  account_id: string;
  icp_profile_id: string;
  score: number;
  tier: string;
  category: string;
  qualifies: boolean;
  raw_points: number;
  max_possible_points: number;
  contributions: RuleContributionDto[];
  calculated_at: string;
}

export interface ScoreExplanationDto {
  account_id: string;
  account_name: string;
  latest_score: LeadScoreDto | null;
  history: LeadScoreDto[];
}

export interface EnrichmentHistoryDto {
  id: string;
  account_id: string;
  provider: string;
  status: string;
  enriched_fields_json: Record<string, unknown> | null;
  error_message: string | null;
  created_at: string;
}

export interface ActivityTimelineDto {
  id: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  actor_type: string;
  metadata_json: Record<string, unknown> | null;
  created_at: string;
}

export interface DuplicateMatchDto {
  id: string;
  match_type: string;
  confidence: number;
  status: string;
  is_safe_exact: boolean;
  source_account_id: string;
  source_account_name: string;
  source_domain: string | null;
  matched_account_id: string;
  matched_account_name: string;
  matched_domain: string | null;
  created_at: string;
  resolved_at: string | null;
}

export interface DuplicateMatchDetailDto extends DuplicateMatchDto {
  merge_preview: {
    primary_account: { id: string; name: string; domain: string | null; contact_count: number };
    secondary_account: { id: string; name: string; domain: string | null; contact_count: number };
    fields: {
      field: string;
      primary_value: string | null;
      secondary_value: string | null;
      resulting_value: string | null;
    }[];
    contacts_to_relink: number;
  };
}

export interface MergeHistoryDto {
  id: string;
  primary_account_id: string;
  merged_account_id: string | null;
  merged_by_user_id: string | null;
  merge_snapshot_json: Record<string, unknown>;
  created_at: string;
}

export interface ImportUploadDto {
  batch_id: string;
  filename: string;
  total_rows: number;
  headers: string[];
  preview_rows: Record<string, string>[];
  suggested_mapping: Record<string, string>;
  r2_stored: boolean;
}

export interface ImportBatchDto {
  id: string;
  filename: string;
  status: string;
  import_type: string | null;
  duplicate_strategy: string | null;
  total_rows: number;
  processed_rows: number;
  valid_rows: number;
  duplicate_rows: number;
  error_rows: number;
  progress: number;
  job_id: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface HubSpotConnectionStatusDto {
  connected: boolean;
  provider: string;
  auth_mode: string | null;
  portal_id: string | null;
  last_verified_at: string | null;
  health: string;
}

export interface HubSpotFieldMappingDto {
  source_field: string;
  target_property: string;
  direction: string;
  is_required: boolean;
}

export interface CrmSyncLogDto {
  id: string;
  account_id: string;
  account_name: string | null;
  action: string;
  status: string;
  request_payload_json: Record<string, unknown> | null;
  response_payload_json: Record<string, unknown> | null;
  error_message: string | null;
  attempt_number: number;
  created_at: string;
}

export interface BackgroundJobDto {
  id: string;
  organization_id: string;
  celery_task_id: string;
  job_type: string;
  target_type: string | null;
  target_id: string | null;
  status: string;
  progress: number;
  error_message: string | null;
  correlation_id: string | null;
  idempotency_key: string | null;
  attempt: number;
  max_retries: number;
  dead_letter: boolean;
  failure_type: string | null;
  metadata_json: Record<string, unknown> | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface WorkerHealthDto {
  status: string;
  redis_reachable: boolean;
  redis_error: string | null;
  active_workers: string[];
  worker_count: number;
  queue_counts: Record<string, number>;
  outbox_pending: number;
  outbox_dead_letter: number;
  checked_at: string;
}

export interface AuditLogDto {
  id: string;
  organization_id: string;
  actor_user_id: string | null;
  actor_email: string | null;
  actor_type: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  metadata_json: Record<string, unknown> | null;
  ip_address: string | null;
  created_at: string;
}

export interface MonitoringSummaryDto {
  api_status: string;
  database_status: string;
  worker_health: WorkerHealthDto;
  jobs: Record<string, number>;
  imports: {
    total_batches: number;
    completed_batches: number;
    failed_batches: number;
    total_valid_rows: number;
    total_error_rows: number;
  };
  crm_sync: {
    total_syncs: number;
    succeeded: number;
    failed: number;
  };
  ai_research: {
    total_runs: number;
    completed: number;
    failed: number;
    avg_latency_ms: number;
    total_tokens: number;
  };
  integration_errors: {
    source: string;
    id: string;
    message: string;
    created_at: string;
  }[];
}

export interface OrganizationDto {
  id: string;
  name: string;
  slug: string;
  is_demo: boolean;
}

export interface OrganizationMemberDto {
  membership_id: string;
  user_id: string;
  email: string;
  full_name: string | null;
  role: string;
}
