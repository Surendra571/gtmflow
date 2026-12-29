/**
 * ISOLATED VISUAL DEVELOPMENT DEMO DATA
 * ---------------------------------------------------------------------------
 * All entities in this file are 100% fictional and strictly isolated from
 * `src/services/apiClient.ts` and any future backend API integration.
 * Replace with TanStack Query / API hooks during Phase 6 integration.
 */

export interface DemoAccount {
  id: string;
  name: string;
  domain: string;
  industry: string;
  employees: number;
  country: string;
  icpScore: number;
  icpTier: "A" | "B" | "C" | "D";
  approvalStatus: "pending_review" | "approved" | "rejected";
  syncStatus: "not_synced" | "synced" | "failed";
  topSignal: string;
  signalConfidence: "high" | "medium" | "low";
  executiveSummary: string;
  icpBreakdown: { rule: string; points: number; matched: boolean }[];
}

export interface DemoNotification {
  id: string;
  title: string;
  detail: string;
  time: string;
  unread: boolean;
}

export const DEMO_WORKSPACES = [
  {
    value: "ws_demo_public",
    label: "GTMFlow Public Demo (Fictional)",
    description: "Read-only fictional sandbox · 5 businesses",
  },
  {
    value: "ws_demo_revops",
    label: "Fictional RevOps Showcase",
    description: "Read-only simulated workspace",
  },
];

export const DEMO_ACCOUNTS: DemoAccount[] = [
  {
    id: "acc-1",
    name: "SecureStack Technologies",
    domain: "securestack-demo.example",
    industry: "Cybersecurity SaaS",
    employees: 250,
    country: "United States",
    icpScore: 94,
    icpTier: "A",
    approvalStatus: "approved",
    syncStatus: "synced",
    topSignal: "Hiring VP of Revenue Operations",
    signalConfidence: "high",
    executiveSummary:
      "[Fictional Demo] Cloud-native zero-trust workload protection platform serving mid-market DevSecOps teams.",
    icpBreakdown: [
      { rule: "Target Industry: Cybersecurity SaaS", points: 30, matched: true },
      { rule: "Employee Count: 50–500 (250)", points: 25, matched: true },
      { rule: "Geography: North America", points: 20, matched: true },
      { rule: "Tech Stack: HubSpot / Snowflake", points: 19, matched: true },
    ],
  },
  {
    id: "acc-2",
    name: "FinEdge Solutions",
    domain: "finedge-demo.example",
    industry: "FinTech",
    employees: 120,
    country: "United Kingdom",
    icpScore: 87,
    icpTier: "A",
    approvalStatus: "pending_review",
    syncStatus: "not_synced",
    topSignal: "Migrating RevOps Stack to HubSpot",
    signalConfidence: "high",
    executiveSummary:
      "[Fictional Demo] B2B treasury and cross-border payment orchestration platform for European SaaS finance teams.",
    icpBreakdown: [
      { rule: "Target Industry: FinTech", points: 30, matched: true },
      { rule: "Employee Count: 50–500 (120)", points: 25, matched: true },
      { rule: "Geography: UK / EU", points: 20, matched: true },
      { rule: "Growth Hiring Velocity", points: 12, matched: true },
    ],
  },
  {
    id: "acc-3",
    name: "CloudBridge Systems",
    domain: "cloudbridge-demo.example",
    industry: "Cloud Infrastructure",
    employees: 400,
    country: "United States",
    icpScore: 91,
    icpTier: "A",
    approvalStatus: "approved",
    syncStatus: "synced",
    topSignal: "Recruiting Director of GTM Systems",
    signalConfidence: "high",
    executiveSummary:
      "[Fictional Demo] Multi-cloud Kubernetes networking and FinOps telemetry fabric for distributed engineering orgs.",
    icpBreakdown: [
      { rule: "Target Industry: Cloud Infrastructure", points: 30, matched: true },
      { rule: "Employee Count: 50–500 (400)", points: 25, matched: true },
      { rule: "Geography: North America", points: 20, matched: true },
      { rule: "Kubernetes + CRM Integration Signal", points: 16, matched: true },
    ],
  },
  {
    id: "acc-4",
    name: "TalentOrbit",
    domain: "talentorbit-demo.example",
    industry: "HR Technology",
    employees: 80,
    country: "Canada",
    icpScore: 74,
    icpTier: "B",
    approvalStatus: "pending_review",
    syncStatus: "not_synced",
    topSignal: "Hiring First Dedicated Sales Operations Lead",
    signalConfidence: "medium",
    executiveSummary:
      "[Fictional Demo] Skills-based workforce planning and structured interviewing SaaS for scaling technology companies.",
    icpBreakdown: [
      { rule: "Target Industry: HR Technology", points: 24, matched: true },
      { rule: "Employee Count: 50–500 (80)", points: 25, matched: true },
      { rule: "Geography: North America", points: 20, matched: true },
      { rule: "Outbound Enrichment Evaluation", points: 5, matched: false },
    ],
  },
  {
    id: "acc-5",
    name: "GrowthPilot Analytics",
    domain: "growthpilot-demo.example",
    industry: "Business Intelligence",
    employees: 180,
    country: "Germany",
    icpScore: 82,
    icpTier: "A",
    approvalStatus: "approved",
    syncStatus: "failed",
    topSignal: "Connected Warehouse Metrics to HubSpot",
    signalConfidence: "high",
    executiveSummary:
      "[Fictional Demo] Self-serve revenue cohort and product-led growth analytics workspace for B2B SaaS operators.",
    icpBreakdown: [
      { rule: "Target Industry: Business Intelligence", points: 28, matched: true },
      { rule: "Employee Count: 50–500 (180)", points: 25, matched: true },
      { rule: "Geography: EU / Germany", points: 20, matched: true },
      { rule: "HubSpot Custom Property Sync", points: 9, matched: true },
    ],
  },
  {
    id: "acc-6",
    name: "Cinder Ops Cloud",
    domain: "cinderops.example",
    industry: "DevOps Automation",
    employees: 310,
    country: "United States",
    icpScore: 95,
    icpTier: "A",
    approvalStatus: "pending_review",
    syncStatus: "not_synced",
    topSignal: "3 Open Enterprise AE Roles",
    signalConfidence: "high",
    executiveSummary:
      "CI/CD observability platform scaling outbound pipeline for Fortune 1000 engineering orgs.",
    icpBreakdown: [
      { rule: "Target Industry: B2B SaaS / DevTools", points: 30, matched: true },
      { rule: "Employee Count: 50–500", points: 25, matched: true },
      { rule: "Geography: North America", points: 20, matched: true },
      { rule: "Active Outbound Hiring", points: 20, matched: true },
    ],
  },
];

export const DEMO_NOTIFICATIONS: DemoNotification[] = [
  {
    id: "notif-1",
    title: "3 Tier-A accounts awaiting approval",
    detail: "Northstar Logistics AI and Cinder Ops Cloud are ready for human review.",
    time: "4m ago",
    unread: true,
  },
  {
    id: "notif-2",
    title: "Claude AI research batch completed",
    detail: "18 buying signals validated against Pydantic schemas.",
    time: "22m ago",
    unread: true,
  },
  {
    id: "notif-3",
    title: "HubSpot sync partial failure",
    detail: "Helios Freight Systems failed field validation; retry available.",
    time: "1h ago",
    unread: false,
  },
];
