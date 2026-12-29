/**
 * ISOLATED VISUAL DEVELOPMENT DEMO DATA — DASHBOARD
 * ---------------------------------------------------------------------------
 * 100% fictional data for GTMFlow dashboard visual development.
 * Strictly isolated from `src/services/apiClient.ts` and backend APIs.
 */

export type DateRangeKey = "7d" | "30d" | "90d";

export interface DashboardKpiSet {
  totalAccounts: { value: string; delta: string; tone: "positive" | "negative" | "neutral" };
  totalContacts: { value: string; delta: string; tone: "positive" | "negative" | "neutral" };
  qualifiedLeads: { value: string; delta: string; tone: "positive" | "negative" | "neutral" };
  highIntentProspects: { value: string; delta: string; tone: "positive" | "negative" | "neutral" };
  pendingApprovals: { value: string; delta: string; tone: "positive" | "negative" | "neutral" };
  crmSyncSuccessRate: { value: string; delta: string; tone: "positive" | "negative" | "neutral" };
}

export const DASHBOARD_KPIS: Record<DateRangeKey, DashboardKpiSet> = {
  "7d": {
    totalAccounts: { value: "428", delta: "+18.4% vs prior 7d", tone: "positive" },
    totalContacts: { value: "1,312", delta: "+21.0% vs prior 7d", tone: "positive" },
    qualifiedLeads: { value: "146", delta: "34.1% qualification rate", tone: "positive" },
    highIntentProspects: { value: "58", delta: "+12 high-confidence signals", tone: "positive" },
    pendingApprovals: { value: "19", delta: "Awaiting human review", tone: "neutral" },
    crmSyncSuccessRate: { value: "98.4%", delta: "2 retries queued", tone: "positive" },
  },
  "30d": {
    totalAccounts: { value: "1,842", delta: "+24.2% vs prior 30d", tone: "positive" },
    totalContacts: { value: "5,490", delta: "+19.6% vs prior 30d", tone: "positive" },
    qualifiedLeads: { value: "612", delta: "33.2% qualification rate", tone: "positive" },
    highIntentProspects: { value: "214", delta: "+41 high-confidence signals", tone: "positive" },
    pendingApprovals: { value: "19", delta: "Avg review SLA: 3.4h", tone: "neutral" },
    crmSyncSuccessRate: { value: "97.6%", delta: "14 failed of 584 syncs", tone: "positive" },
  },
  "90d": {
    totalAccounts: { value: "5,120", delta: "+38.7% vs prior 90d", tone: "positive" },
    totalContacts: { value: "15,840", delta: "+31.2% vs prior 90d", tone: "positive" },
    qualifiedLeads: { value: "1,790", delta: "35.0% qualification rate", tone: "positive" },
    highIntentProspects: { value: "604", delta: "+118 high-confidence signals", tone: "positive" },
    pendingApprovals: { value: "19", delta: "Backlog reduced 42%", tone: "positive" },
    crmSyncSuccessRate: { value: "98.1%", delta: "1,642 synced to HubSpot", tone: "positive" },
  },
};

export interface TrendPoint {
  label: string;
  qualified: number;
  imported: number;
}

export const LEAD_QUALIFICATION_TREND: Record<DateRangeKey, TrendPoint[]> = {
  "7d": [
    { label: "Mon", qualified: 18, imported: 52 },
    { label: "Tue", qualified: 24, imported: 68 },
    { label: "Wed", qualified: 21, imported: 61 },
    { label: "Thu", qualified: 29, imported: 84 },
    { label: "Fri", qualified: 32, imported: 91 },
    { label: "Sat", qualified: 10, imported: 34 },
    { label: "Sun", qualified: 12, imported: 38 },
  ],
  "30d": [
    { label: "W1", qualified: 128, imported: 390 },
    { label: "W2", qualified: 145, imported: 430 },
    { label: "W3", qualified: 162, imported: 485 },
    { label: "W4", qualified: 177, imported: 537 },
  ],
  "90d": [
    { label: "Oct", qualified: 510, imported: 1510 },
    { label: "Nov", qualified: 595, imported: 1720 },
    { label: "Dec", qualified: 685, imported: 1890 },
  ],
};

export const ACCOUNT_ACQUISITION_DATA = [
  { channel: "CSV Imports", imported: 920, enriched: 874, qualified: 342 },
  { channel: "Manual Entry", imported: 215, enriched: 210, qualified: 118 },
  { channel: "Inbound Enrichment", imported: 412, enriched: 398, qualified: 104 },
  { channel: "Partner Lists", imported: 295, enriched: 260, qualified: 48 },
];

export const ICP_DISTRIBUTION_DATA = [
  { tier: "Tier A (80–100)", count: 318, percentage: 34, color: "#F97316" },
  { tier: "Tier B (60–79)", count: 446, percentage: 41, color: "#FB923C" },
  { tier: "Tier C (40–59)", count: 214, percentage: 18, color: "#FDBA74" },
  { tier: "Tier D (< 40)", count: 94, percentage: 7, color: "#E7E5E4" },
];

export const BUYING_SIGNALS_DATA = [
  { type: "Hiring Velocity", count: 84, share: 39, color: "#F97316" },
  { type: "Funding & Expansion", count: 52, share: 24, color: "#16A34A" },
  { type: "Tech Stack Adoption", count: 41, share: 19, color: "#2563EB" },
  { type: "Leadership Change", count: 26, share: 12, color: "#D97706" },
  { type: "Other Signals", count: 11, share: 6, color: "#78716C" },
];

export const CRM_SYNC_OVERVIEW = {
  synced: 570,
  pendingApproval: 19,
  failed: 14,
  totalEligible: 603,
};

export type AgentEventType =
  | "prospect_imported"
  | "company_normalized"
  | "duplicate_detected"
  | "enrichment_completed"
  | "icp_calculated"
  | "ai_research_completed"
  | "approval_requested"
  | "crm_sync_completed";

export interface AgentActivityEvent {
  id: string;
  type: AgentEventType;
  title: string;
  description: string;
  accountName: string;
  timestamp: string;
  status: "success" | "warning" | "info" | "brand";
  statusLabel: string;
}

export const AGENT_ACTIVITY_EVENTS: AgentActivityEvent[] = [
  {
    id: "evt-1",
    type: "crm_sync_completed",
    title: "CRM sync completed",
    description: "Upserted company & 3 primary contacts to HubSpot after human approval.",
    accountName: "VerveCloud Security",
    timestamp: "2m ago",
    status: "success",
    statusLabel: "Synced",
  },
  {
    id: "evt-2",
    type: "approval_requested",
    title: "Approval requested",
    description: "Tier-A account queued for human review with 3 verified buying signals.",
    accountName: "Cinder Ops Cloud",
    timestamp: "6m ago",
    status: "warning",
    statusLabel: "Pending Review",
  },
  {
    id: "evt-3",
    type: "ai_research_completed",
    title: "AI research completed",
    description: "Claude AI structured report validated via Pydantic schema (claude-3-7-sonnet-latest).",
    accountName: "Northstar Logistics AI",
    timestamp: "11m ago",
    status: "brand",
    statusLabel: "Validated",
  },
  {
    id: "evt-4",
    type: "icp_calculated",
    title: "ICP score calculated",
    description: "Deterministic Python engine scored 92/100 (Tier A) across 4 rules.",
    accountName: "Northstar Logistics AI",
    timestamp: "12m ago",
    status: "info",
    statusLabel: "Score 92",
  },
  {
    id: "evt-5",
    type: "enrichment_completed",
    title: "Enrichment completed",
    description: "Attached headcount (240), HQ (Austin, TX), and SaaS firmographics.",
    accountName: "Northstar Logistics AI",
    timestamp: "14m ago",
    status: "success",
    statusLabel: "Enriched",
  },
  {
    id: "evt-6",
    type: "duplicate_detected",
    title: "Duplicate detected",
    description: "Exact normalized domain match (kestrelbio.example) flagged for operator merge.",
    accountName: "Kestrel BioAnalytics",
    timestamp: "24m ago",
    status: "warning",
    statusLabel: "Conflict",
  },
  {
    id: "evt-7",
    type: "company_normalized",
    title: "Company normalized",
    description: "Canonicalized domain and stripped legal suffix from batch #48.",
    accountName: "Helios Freight Systems",
    timestamp: "31m ago",
    status: "info",
    statusLabel: "Normalized",
  },
  {
    id: "evt-8",
    type: "prospect_imported",
    title: "Prospect imported",
    description: "Parsed 120 rows from Q4_Outbound_MidMarket.csv stored in Cloudflare R2.",
    accountName: "Batch #48",
    timestamp: "35m ago",
    status: "success",
    statusLabel: "Imported",
  },
];

export interface AutomationWorkflow {
  id: string;
  name: string;
  trigger: string;
  status: "active" | "paused";
  runs24h: number;
  successRate: string;
}

export interface AutomationExecution {
  id: string;
  workflowName: string;
  accountName: string;
  status: "succeeded" | "failed";
  duration: string;
  timestamp: string;
  errorDetail?: string;
}

export const AUTOMATION_WORKFLOWS: AutomationWorkflow[] = [
  {
    id: "wf-1",
    name: "Post-Import Normalize & Dedup",
    trigger: "On CSV/XLSX Batch Confirm",
    status: "active",
    runs24h: 14,
    successRate: "100%",
  },
  {
    id: "wf-2",
    name: "Deterministic ICP Re-Score",
    trigger: "On Enrichment Completed",
    status: "active",
    runs24h: 128,
    successRate: "100%",
  },
  {
    id: "wf-3",
    name: "Tier-A Claude AI Research",
    trigger: "ICP Score ≥ 80 (Never Auto-Approves)",
    status: "active",
    runs24h: 42,
    successRate: "95.2%",
  },
  {
    id: "wf-4",
    name: "Approved Record HubSpot Upsert",
    trigger: "Manual Human Approval Only",
    status: "active",
    runs24h: 31,
    successRate: "96.8%",
  },
];

export const AUTOMATION_EXECUTIONS: AutomationExecution[] = [
  {
    id: "exec-1",
    workflowName: "Approved Record HubSpot Upsert",
    accountName: "VerveCloud Security",
    status: "succeeded",
    duration: "1.4s",
    timestamp: "2m ago",
  },
  {
    id: "exec-2",
    workflowName: "Tier-A Claude AI Research",
    accountName: "Cinder Ops Cloud",
    status: "succeeded",
    duration: "4.8s",
    timestamp: "7m ago",
  },
  {
    id: "exec-3",
    workflowName: "Approved Record HubSpot Upsert",
    accountName: "Helios Freight Systems",
    status: "failed",
    duration: "2.1s",
    timestamp: "46m ago",
    errorDetail: "HubSpot 422: Missing required custom property mapping for 'industry_segment'.",
  },
  {
    id: "exec-4",
    workflowName: "Tier-A Claude AI Research",
    accountName: "Solstice Data Grid",
    status: "failed",
    duration: "12.0s",
    timestamp: "2h ago",
    errorDetail: "Claude API timeout (504) after 3 retries.",
  },
];
