/**
 * ISOLATED VISUAL DEVELOPMENT DEMO DATA — ALL PAGES
 * ---------------------------------------------------------------------------
 * 100% fictional data for GTMFlow frontend pages.
 * Strictly isolated from `src/services/apiClient.ts` and `src/services/gtmflowApi.ts`.
 */

export interface DemoContact {
  id: string;
  name: string;
  email: string;
  title: string;
  department: "Revenue" | "Engineering" | "Operations" | "Executive" | "Marketing";
  seniority: "C-Level" | "VP" | "Director" | "Manager";
  companyName: string;
  status: "verified" | "pending_enrichment" | "bounced";
}

export interface DemoImportBatch {
  id: string;
  filename: string;
  status: "completed" | "processing" | "failed";
  totalRows: number;
  validRows: number;
  duplicateRows: number;
  errorRows: number;
  progress: number;
  createdAt: string;
}

export interface DemoIcpRule {
  id: string;
  name: string;
  criterion: string;
  weight: number;
  enabled: boolean;
}

export interface DemoAiResearch {
  accountId: string;
  accountName: string;
  domain: string;
  model: string;
  icpScore: number;
  overview: string;
  businessModel: string;
  painPoints: string[];
  buyingSignals: {
    type: string;
    title: string;
    confidence: "high" | "medium" | "low";
    evidence: string;
    sourceUrl: string;
  }[];
  icpFitExplanation: string;
  outreachAngle: string;
}

export interface DemoApprovalHistoryItem {
  id: string;
  accountName: string;
  decision: "approved" | "rejected" | "changes_requested";
  decidedBy: string;
  notes: string;
  timestamp: string;
}

export interface DemoBackgroundJob {
  id: string;
  celeryTaskId: string;
  type: "import_parse" | "enrich" | "ai_research" | "hubspot_sync" | "recalc_icp";
  target: string;
  status: "queued" | "running" | "completed" | "failed";
  progress: number;
  startedAt: string;
  errorMessage?: string;
}

export interface DemoAuditLog {
  id: string;
  category: "user" | "record" | "approval" | "integration";
  actor: string;
  action: string;
  resource: string;
  detail: string;
  timestamp: string;
}

export const DEMO_CONTACTS: DemoContact[] = [
  {
    id: "cnt-1",
    name: "Maya Patel",
    email: "maya.patel@northstarlogistics.example",
    title: "VP of Revenue Operations",
    department: "Revenue",
    seniority: "VP",
    companyName: "Northstar Logistics AI",
    status: "verified",
  },
  {
    id: "cnt-2",
    name: "Liam O'Connor",
    email: "liam@vervecloud.example",
    title: "Chief Revenue Officer",
    department: "Executive",
    seniority: "C-Level",
    companyName: "VerveCloud Security",
    status: "verified",
  },
  {
    id: "cnt-3",
    name: "Elena Rostova",
    email: "elena.r@kestrelbio.example",
    title: "Director of Commercial Ops",
    department: "Operations",
    seniority: "Director",
    companyName: "Kestrel BioAnalytics",
    status: "pending_enrichment",
  },
  {
    id: "cnt-4",
    name: "Jonas Weber",
    email: "j.weber@heliosfreight.example",
    title: "Head of IT Systems",
    department: "Engineering",
    seniority: "Director",
    companyName: "Helios Freight Systems",
    status: "verified",
  },
  {
    id: "cnt-5",
    name: "Chloe Vance",
    email: "chloe@cinderops.example",
    title: "VP of Enterprise Sales",
    department: "Revenue",
    seniority: "VP",
    companyName: "Cinder Ops Cloud",
    status: "verified",
  },
  {
    id: "cnt-6",
    name: "Noah Takahashi",
    email: "noah@brambleretail.example",
    title: "Growth Marketing Manager",
    department: "Marketing",
    seniority: "Manager",
    companyName: "Bramble Retail Tech",
    status: "bounced",
  },
];

export const DEMO_IMPORT_BATCHES: DemoImportBatch[] = [
  {
    id: "imp-48",
    filename: "Q4_Outbound_MidMarket.csv",
    status: "completed",
    totalRows: 120,
    validRows: 108,
    duplicateRows: 8,
    errorRows: 4,
    progress: 100,
    createdAt: "Today, 11:45 AM",
  },
  {
    id: "imp-47",
    filename: "EMEA_Security_Targets.xlsx",
    status: "processing",
    totalRows: 250,
    validRows: 164,
    duplicateRows: 11,
    errorRows: 2,
    progress: 68,
    createdAt: "Today, 12:18 PM",
  },
  {
    id: "imp-46",
    filename: "Legacy_Conference_List.csv",
    status: "failed",
    totalRows: 85,
    validRows: 0,
    duplicateRows: 0,
    errorRows: 85,
    progress: 100,
    createdAt: "Yesterday",
  },
];

export const DEMO_CSV_PREVIEW_ROWS = [
  {
    company_name: "Northstar Logistics AI",
    domain: "https://www.northstarlogistics.example/",
    industry: "Supply Chain SaaS",
    employees: "240",
    country: "United States",
    contact_email: "maya.patel@northstarlogistics.example",
  },
  {
    company_name: "Cinder Ops Cloud",
    domain: "cinderops.example",
    industry: "DevOps Automation",
    employees: "310",
    country: "United States",
    contact_email: "chloe@cinderops.example",
  },
  {
    company_name: "Invalid Row Sample",
    domain: "not-a-domain",
    industry: "",
    employees: "N/A",
    country: "US",
    contact_email: "invalid-email",
  },
];

export const DEMO_ICP_RULES: DemoIcpRule[] = [
  {
    id: "rule-1",
    name: "Target Industry Match",
    criterion: "Industry in [B2B SaaS, Cybersecurity, DevOps, Supply Chain SaaS]",
    weight: 30,
    enabled: true,
  },
  {
    id: "rule-2",
    name: "Mid-Market Headcount",
    criterion: "Employee count between 50 and 500",
    weight: 25,
    enabled: true,
  },
  {
    id: "rule-3",
    name: "Core Geographies",
    criterion: "HQ Country in [United States, Canada, United Kingdom, Germany]",
    weight: 20,
    enabled: true,
  },
  {
    id: "rule-4",
    name: "GTM Tech Stack & Hiring",
    criterion: "Active HubSpot usage or RevOps / AE hiring signals",
    weight: 25,
    enabled: true,
  },
];

export const DEMO_AI_RESEARCH: DemoAiResearch[] = [
  {
    accountId: "acc-1",
    accountName: "Northstar Logistics AI",
    domain: "northstarlogistics.example",
    model: "claude-3-7-sonnet-latest (Pydantic Validated)",
    icpScore: 92,
    overview:
      "Northstar Logistics AI builds predictive freight routing and carrier dispatch software for mid-market 3PLs across North America.",
    businessModel:
      "Annual B2B SaaS seat + shipment-volume tiered contracts targeting VP Supply Chain and RevOps buyers.",
    painPoints: [
      "Manual prospect list hygiene slowing down outbound SDR ramp.",
      "Fragmented account intelligence across carrier & shipper verticals.",
      "Need for strict human review before pushing enriched records into HubSpot.",
    ],
    buyingSignals: [
      {
        type: "Hiring",
        title: "Hiring VP of Revenue Operations",
        confidence: "high",
        evidence: "Job posting mentions building automated HubSpot + outbound enrichment pipelines.",
        sourceUrl: "https://northstarlogistics.example/careers/vp-revops",
      },
      {
        type: "Tech Adoption",
        title: "HubSpot Enterprise Migration",
        confidence: "medium",
        evidence: "Engineering blog references consolidating CRM workflows onto HubSpot.",
        sourceUrl: "https://northstarlogistics.example/blog/crm-scale",
      },
    ],
    icpFitExplanation:
      "Scored 92/100 (Tier A) deterministically: matches Target Industry (+30), 240 employees in 50–500 range (+25), US HQ (+20), and active RevOps hiring (+17).",
    outreachAngle:
      "Lead with how GTMFlow pairs deterministic ICP scoring with human-gated HubSpot sync so their new VP RevOps scales outbound without polluting CRM data.",
  },
  {
    accountId: "acc-6",
    accountName: "Cinder Ops Cloud",
    domain: "cinderops.example",
    model: "claude-3-7-sonnet-latest (Pydantic Validated)",
    icpScore: 95,
    overview:
      "Cinder Ops Cloud provides Kubernetes cost and CI/CD pipeline observability for mid-market engineering teams.",
    businessModel: "Product-led growth transitioning to enterprise outbound sales-assisted motion.",
    painPoints: [
      "High volume of PLG signups lacking firmographic enrichment and ICP prioritization.",
      "Sales reps spending 30+ minutes manually researching accounts before outreach.",
    ],
    buyingSignals: [
      {
        type: "Hiring",
        title: "3 Open Enterprise AE Roles",
        confidence: "high",
        evidence: "Scaling US East & West enterprise pods in Q1.",
        sourceUrl: "https://cinderops.example/jobs",
      },
    ],
    icpFitExplanation:
      "Scored 95/100 (Tier A) deterministically: DevOps Automation (+30), 310 employees (+25), US HQ (+20), and active outbound hiring (+20).",
    outreachAngle:
      "Highlight automated enrichment + Claude AI buying signals to help their 3 new Enterprise AEs prioritize Tier-A PLG accounts.",
  },
];

export const DEMO_APPROVAL_HISTORY: DemoApprovalHistoryItem[] = [
  {
    id: "apr-1",
    accountName: "VerveCloud Security",
    decision: "approved",
    decidedBy: "Alex Kim",
    notes: "Strong Series B EMEA expansion signal; approved for HubSpot sync.",
    timestamp: "Today, 10:15 AM",
  },
  {
    id: "apr-2",
    accountName: "Bramble Retail Tech",
    decision: "rejected",
    decidedBy: "Alex Kim",
    notes: "42 employees — below mid-market ICP threshold.",
    timestamp: "Yesterday, 4:40 PM",
  },
  {
    id: "apr-3",
    accountName: "Kestrel BioAnalytics",
    decision: "changes_requested",
    decidedBy: "Jordan Lee",
    notes: "Verify primary contact email before final approval.",
    timestamp: "Yesterday, 2:10 PM",
  },
];

export const DEMO_HUBSPOT_MAPPINGS = [
  { gtmflowField: "company.name", hubspotProperty: "name", direction: "GTMFlow → HubSpot", required: true },
  { gtmflowField: "company.normalized_domain", hubspotProperty: "domain", direction: "GTMFlow → HubSpot", required: true },
  { gtmflowField: "company.industry", hubspotProperty: "industry", direction: "GTMFlow → HubSpot", required: false },
  { gtmflowField: "company.icp_score", hubspotProperty: "gtmflow_icp_score", direction: "GTMFlow → HubSpot", required: false },
  { gtmflowField: "company.icp_tier", hubspotProperty: "gtmflow_icp_tier", direction: "GTMFlow → HubSpot", required: false },
];

export const DEMO_SYNC_HISTORY = [
  {
    id: "sync-1",
    accountName: "VerveCloud Security",
    action: "create_company + upsert_contacts",
    hubspotId: "hs_comp_88412",
    status: "success" as const,
    timestamp: "2m ago",
  },
  {
    id: "sync-2",
    accountName: "Helios Freight Systems",
    action: "update_company",
    hubspotId: "—",
    status: "failed" as const,
    timestamp: "46m ago",
    error: "422 Unprocessable Entity: missing custom property 'industry_segment'",
  },
];

export const DEMO_BACKGROUND_JOBS: DemoBackgroundJob[] = [
  {
    id: "job-1",
    celeryTaskId: "cel_01j9x8a2",
    type: "import_parse",
    target: "EMEA_Security_Targets.xlsx",
    status: "running",
    progress: 68,
    startedAt: "1m ago",
  },
  {
    id: "job-2",
    celeryTaskId: "cel_01j9x89f",
    type: "ai_research",
    target: "Cinder Ops Cloud",
    status: "queued",
    progress: 0,
    startedAt: "Queued",
  },
  {
    id: "job-3",
    celeryTaskId: "cel_01j9x84c",
    type: "hubspot_sync",
    target: "VerveCloud Security",
    status: "completed",
    progress: 100,
    startedAt: "3m ago",
  },
  {
    id: "job-4",
    celeryTaskId: "cel_01j9x79a",
    type: "hubspot_sync",
    target: "Helios Freight Systems",
    status: "failed",
    progress: 100,
    startedAt: "46m ago",
    errorMessage: "HubSpot API returned 422 on custom property 'industry_segment'.",
  },
];

export const DEMO_AUDIT_LOGS: DemoAuditLog[] = [
  {
    id: "aud-1",
    category: "approval",
    actor: "Alex Kim (user)",
    action: "company.approved",
    resource: "VerveCloud Security",
    detail: "Approved Tier-A account (ICP 88) for HubSpot CRM sync.",
    timestamp: "Today, 10:15 AM",
  },
  {
    id: "aud-2",
    category: "integration",
    actor: "Celery Worker (system)",
    action: "crm.hubspot_sync_failed",
    resource: "Helios Freight Systems",
    detail: "Attempt #3 failed with HubSpot 422 property validation error.",
    timestamp: "Today, 11:30 AM",
  },
  {
    id: "aud-3",
    category: "record",
    actor: "Alex Kim (user)",
    action: "import.batch_confirmed",
    resource: "Q4_Outbound_MidMarket.csv",
    detail: "Confirmed column mapping for 120 prospect rows.",
    timestamp: "Today, 11:45 AM",
  },
  {
    id: "aud-4",
    category: "user",
    actor: "Jordan Lee (user)",
    action: "icp_profile.updated",
    resource: "Core Mid-Market SaaS",
    detail: "Updated Target Industry weight to 30 points.",
    timestamp: "Yesterday, 3:20 PM",
  },
];

export const DEMO_TEAM_MEMBERS = [
  { id: "mem-1", name: "Alex Kim", email: "alex.kim@demo.gtmflow", role: "admin" as const },
  { id: "mem-2", name: "Jordan Lee", email: "jordan.lee@demo.gtmflow", role: "operator" as const },
  { id: "mem-3", name: "Samira Noor", email: "samira.noor@demo.gtmflow", role: "viewer" as const },
];
