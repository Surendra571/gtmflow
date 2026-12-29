import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Activity,
  Building2,
  Calendar,
  CheckCircle2,
  FileSpreadsheet,
  Inbox,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  Upload,
  Users,
  Zap,
} from "lucide-react";
import {
  Button,
  Drawer,
  Dropdown,
  EmptyState,
  ErrorState,
  Input,
  Modal,
  SkeletonCard,
  SkeletonTable,
  StatCard,
  StatusBadge,
  useToast,
} from "@/components/ui";
import { useAuthSession } from "@/app/AuthSessionContext";
import { DEMO_ACCOUNTS, type DemoAccount } from "@/data/demo/demoWorkspace";
import {
  DASHBOARD_KPIS,
  type AgentActivityEvent,
  type AutomationExecution,
  type AutomationWorkflow,
  type DateRangeKey,
} from "@/data/demo/dashboardDemoData";
import {
  AccountAcquisitionChart,
  BuyingSignalsChart,
  CrmSyncOverviewChart,
  IcpDistributionChart,
  LeadQualificationChart,
} from "@/features/dashboard/components/AnalyticsCharts";
import { AgentActivityPanel } from "@/features/dashboard/components/AgentActivityPanel";
import { PendingApprovalsPanel } from "@/features/dashboard/components/PendingApprovalsPanel";
import { AutomationPanel } from "@/features/dashboard/components/AutomationPanel";
import { ApiClientError } from "@/services/apiClient";
import { gtmflowApi, type AccountDto } from "@/services/gtmflowApi";

type ViewState = "ready" | "loading" | "empty" | "error";

export function OverviewPage() {
  const navigate = useNavigate();
  const { pushToast } = useToast();
  const { token, organizationId, isDemo } = useAuthSession();

  const [dateRange, setDateRange] = useState<DateRangeKey>("30d");
  const [viewState, setViewState] = useState<ViewState>("ready");
  const [apiError, setApiError] = useState<string | null>(null);
  const [orgName, setOrgName] = useState("GTMFlow Public Demo (Fictional)");

  const [liveAccounts, setLiveAccounts] = useState<AccountDto[]>([]);
  const [livePendingApprovals, setLivePendingApprovals] = useState<DemoAccount[]>([]);
  const [liveEvents, setLiveEvents] = useState<AgentActivityEvent[]>([]);
  const [liveWorkflows, setLiveWorkflows] = useState<AutomationWorkflow[]>([]);
  const [liveExecutions, setLiveExecutions] = useState<AutomationExecution[]>([]);
  const [liveCounts, setLiveCounts] = useState({
    accounts: 0,
    contacts: 0,
    qualified: 0,
    highIntent: 0,
    pendingApprovals: 0,
    syncRate: "0%",
  });

  const [selectedAccount, setSelectedAccount] = useState<DemoAccount | null>(null);
  const [importModalOpen, setImportModalOpen] = useState(false);
  const [researchModalOpen, setResearchModalOpen] = useState(false);
  const [importBatchName, setImportBatchName] = useState("Q1_MidMarket_SaaS.csv");
  const [selectedResearchIds, setSelectedResearchIds] = useState<string[]>(["acc-1", "acc-6"]);
  const [submittingResearch, setSubmittingResearch] = useState(false);

  const loadLiveOverview = useCallback(async () => {
    if (isDemo) return;
    setViewState("loading");
    setApiError(null);
    const ctx = { token, organizationId, demoMode: isDemo };
    try {
      const [org, accs, contacts, approvals, monitoring, activityRes, wfRes, execRes] =
        await Promise.all([
          gtmflowApi.getCurrentOrganization(ctx),
          gtmflowApi.listAccounts({ page: 1, page_size: 25 }, ctx),
          gtmflowApi.listContacts({ page: 1, page_size: 1 }, ctx),
          gtmflowApi.listApprovals({ status: "pending_review" }, ctx),
          gtmflowApi.getMonitoringSummary(ctx),
          gtmflowApi.listActivityEvents({ page: 1, page_size: 8 }, ctx).catch(() => ({ items: [] })),
          gtmflowApi.listWorkflows(ctx).catch(() => []),
          gtmflowApi.listAutomationExecutions(ctx).catch(() => []),
        ]);
      setOrgName(org.name);
      const accountItems = Array.isArray(accs?.items) ? accs.items : [];
      const approvalItems = Array.isArray(approvals?.items) ? approvals.items : [];
      const activityItems = Array.isArray(activityRes?.items) ? activityRes.items : [];
      const workflowItems = Array.isArray(wfRes) ? wfRes : [];
      const executionItems = Array.isArray(execRes) ? execRes : [];

      setLiveAccounts(accountItems);
      setLivePendingApprovals(
        approvalItems.map((ap) => ({
          id: ap.account_id,
          name: ap.account_name,
          domain: ap.account_domain ?? "—",
          industry: "Workspace Account",
          employees: 0,
          country: "—",
          icpScore: ap.icp_score ?? 0,
          icpTier: (ap.icp_tier as "A" | "B" | "C" | "D") ?? "B",
          approvalStatus: "pending_review",
          syncStatus: "not_synced",
          topSignal: ap.summary ?? "Pending human review",
          signalConfidence: "high",
          executiveSummary: ap.summary ?? "Review research in Approvals Inbox.",
          icpBreakdown: [],
        }))
      );
      setLiveEvents(
        activityItems.map((ev) => ({
          id: ev.id,
          type: "ai_research_completed",
          title: ev.title,
          description: ev.description,
          accountName: ev.account_name ?? "Workspace",
          timestamp: new Date(ev.created_at).toLocaleTimeString(),
          status: ev.status === "failed" ? "warning" : ev.status === "success" ? "success" : "brand",
          statusLabel: ev.status,
        }))
      );
      setLiveWorkflows(
        workflowItems.map((w) => ({
          id: w.id,
          name: w.name,
          trigger: w.trigger_type,
          status: w.is_active ? "active" : "paused",
          runs24h: 0,
          successRate: "—",
        }))
      );
      setLiveExecutions(
        executionItems.map((ex) => ({
          id: ex.id,
          workflowName: ex.workflow_name,
          accountName: ex.account_name ?? "Workspace",
          status: ex.status === "failed" ? "failed" : "succeeded",
          duration: "—",
          timestamp: new Date(ex.created_at).toLocaleTimeString(),
          errorDetail: ex.error_message ?? undefined,
        }))
      );
      const qualifiedCount = accountItems.filter((a) => (a.icp_score ?? 0) >= 60).length;
      const highIntentCount = accountItems.filter((a) => (a.icp_score ?? 0) >= 80).length;
      const totalSyncs = monitoring?.crm_sync?.total_syncs ?? 0;
      const syncRate =
        totalSyncs > 0
          ? `${Math.round(((monitoring?.crm_sync?.succeeded ?? 0) / totalSyncs) * 100)}%`
          : "0%";
      setLiveCounts({
        accounts: accs?.total ?? 0,
        contacts: contacts?.total ?? 0,
        qualified: qualifiedCount,
        highIntent: highIntentCount,
        pendingApprovals: approvals?.total ?? 0,
        syncRate,
      });
      setSelectedResearchIds(accountItems.slice(0, 2).map((a) => a.id));
      setViewState((accs?.total ?? 0) === 0 ? "empty" : "ready");
    } catch (err) {
      setApiError(
        err instanceof ApiClientError ? err.message : "Failed to load dashboard metrics."
      );
      setViewState("error");
    }
  }, [isDemo, organizationId, token]);

  useEffect(() => {
    void loadLiveOverview();
  }, [loadLiveOverview]);

  const demoKpis = DASHBOARD_KPIS[dateRange];

  function toggleResearchTarget(id: string) {
    setSelectedResearchIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  }

  async function handleStartResearch() {
    if (isDemo) {
      setResearchModalOpen(false);
      pushToast({
        variant: "info",
        title: "Demo Mode — Read Only",
        description: `Queued preview for ${selectedResearchIds.length} accounts (live Claude AI disabled in demo).`,
      });
      return;
    }
    if (submittingResearch || selectedResearchIds.length === 0) return;
    setSubmittingResearch(true);
    const ctx = { token, organizationId, demoMode: isDemo };
    try {
      await Promise.all(
        selectedResearchIds.map((id) => gtmflowApi.triggerCompanyResearch(id, ctx))
      );
      setResearchModalOpen(false);
      pushToast({
        variant: "success",
        title: "AI Research Started",
        description: `Queued Claude AI research for ${selectedResearchIds.length} account(s).`,
      });
      void loadLiveOverview();
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Failed to Start Research",
        description: err instanceof ApiClientError ? err.message : "Research request failed.",
      });
    } finally {
      setSubmittingResearch(false);
    }
  }

  const researchCandidateList = isDemo
    ? DEMO_ACCOUNTS.map((a) => ({
        id: a.id,
        name: a.name,
        domain: a.domain,
        icpScore: a.icpScore,
      }))
    : liveAccounts.map((a) => ({
        id: a.id,
        name: a.name,
        domain: a.domain ?? a.normalized_domain ?? "—",
        icpScore: a.icp_score ?? 0,
      }));

  return (
    <div className="space-y-8">
      {/* TOP SECTION */}
      <section className="rounded-2xl border border-[#E7E5E4] bg-gradient-to-br from-white via-white to-[#FFF7ED] p-5 sm:p-6 shadow-card">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2.5">
              <StatusBadge variant="brand">
                {isDemo ? "GTMFlow Public Demo (Fictional)" : orgName}
              </StatusBadge>
              <span className="text-xs text-[#78716C]">Human-in-the-loop CRM Gate Active</span>
            </div>
            <h1 className="font-heading text-2xl font-extrabold tracking-tight text-[#1C1917] sm:text-3xl">
              {isDemo ? "Welcome back, Alex" : `${orgName} Overview`}
            </h1>
            <p className="text-sm text-[#78716C]">
              Monitor prospect ingestion, deterministic ICP qualification, Claude AI research, and
              HubSpot sync health.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="w-44">
              <Dropdown
                value={dateRange}
                onChange={(v) => setDateRange(v as DateRangeKey)}
                options={[
                  {
                    value: "7d",
                    label: "Last 7 days",
                    icon: <Calendar className="h-3.5 w-3.5 text-[#F97316]" />,
                  },
                  {
                    value: "30d",
                    label: "Last 30 days",
                    icon: <Calendar className="h-3.5 w-3.5 text-[#F97316]" />,
                  },
                  {
                    value: "90d",
                    label: "Last 90 days",
                    icon: <Calendar className="h-3.5 w-3.5 text-[#F97316]" />,
                  },
                ]}
              />
            </div>

            {isDemo && (
              <div className="w-36">
                <Dropdown
                  value={viewState}
                  onChange={(v) => setViewState(v as ViewState)}
                  options={[
                    { value: "ready", label: "View: Live Demo" },
                    { value: "loading", label: "View: Loading" },
                    { value: "empty", label: "View: Empty" },
                    { value: "error", label: "View: Error" },
                  ]}
                />
              </div>
            )}

            <Button
              variant="outline"
              leftIcon={<Upload className="h-4 w-4" />}
              onClick={() => (isDemo ? setImportModalOpen(true) : navigate("/imports"))}
            >
              Import Prospects
            </Button>
            <Button
              leftIcon={<Sparkles className="h-4 w-4" />}
              onClick={() => setResearchModalOpen(true)}
            >
              Start AI Research
            </Button>
          </div>
        </div>
      </section>

      {/* LOADING / EMPTY / ERROR STATES */}
      {viewState === "loading" && (
        <div className="space-y-6" aria-label="Loading dashboard">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
            {Array.from({ length: 6 }).map((_, idx) => (
              <SkeletonCard key={idx} />
            ))}
          </div>
          <div className="grid gap-6 lg:grid-cols-2">
            <SkeletonTable rows={4} />
            <SkeletonTable rows={4} />
          </div>
        </div>
      )}

      {viewState === "empty" && (
        <EmptyState
          icon={<Inbox className="h-6 w-6" />}
          title="No prospect data for this workspace yet"
          description="Upload a CSV or XLSX prospect list to begin normalization, deterministic ICP scoring, and Claude AI buying signal research."
          action={
            <Button
              leftIcon={<Upload className="h-4 w-4" />}
              onClick={() => (isDemo ? setImportModalOpen(true) : navigate("/imports"))}
            >
              Import First Prospect Batch
            </Button>
          }
        />
      )}

      {viewState === "error" && (
        <ErrorState
          title="Unable to load GTMFlow dashboard metrics"
          message={
            apiError ??
            "Simulated API error state for visual verification. Retry to restore the fictional demo workspace."
          }
          onRetry={() => (isDemo ? setViewState("ready") : void loadLiveOverview())}
        />
      )}

      {/* READY DASHBOARD CONTENT */}
      {viewState === "ready" && (
        <>
          {/* 6 KPI CARDS */}
          <section aria-label="Key performance indicators">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
              <StatCard
                label="Total Accounts"
                value={isDemo ? demoKpis.totalAccounts.value : String(liveCounts.accounts)}
                delta={isDemo ? demoKpis.totalAccounts.delta : "Live workspace"}
                deltaTone={isDemo ? demoKpis.totalAccounts.tone : "neutral"}
                icon={<Building2 className="h-5 w-5" />}
              />
              <StatCard
                label="Total Contacts"
                value={isDemo ? demoKpis.totalContacts.value : String(liveCounts.contacts)}
                delta={isDemo ? demoKpis.totalContacts.delta : "Tenant scoped"}
                deltaTone={isDemo ? demoKpis.totalContacts.tone : "neutral"}
                icon={<Users className="h-5 w-5" />}
              />
              <StatCard
                label="Qualified Leads"
                value={isDemo ? demoKpis.qualifiedLeads.value : String(liveCounts.qualified)}
                delta={isDemo ? demoKpis.qualifiedLeads.delta : "ICP ≥ 60"}
                deltaTone={isDemo ? demoKpis.qualifiedLeads.tone : "positive"}
                icon={<TrendingUp className="h-5 w-5" />}
              />
              <StatCard
                label="High-Intent Prospects"
                value={isDemo ? demoKpis.highIntentProspects.value : String(liveCounts.highIntent)}
                delta={isDemo ? demoKpis.highIntentProspects.delta : "ICP ≥ 80"}
                deltaTone={isDemo ? demoKpis.highIntentProspects.tone : "positive"}
                icon={<Zap className="h-5 w-5" />}
              />
              <StatCard
                label="Pending Approvals"
                value={
                  isDemo ? demoKpis.pendingApprovals.value : String(liveCounts.pendingApprovals)
                }
                delta={isDemo ? demoKpis.pendingApprovals.delta : "Human gate"}
                deltaTone={isDemo ? demoKpis.pendingApprovals.tone : "neutral"}
                icon={<ShieldCheck className="h-5 w-5" />}
              />
              <StatCard
                label="CRM Sync Rate"
                value={isDemo ? demoKpis.crmSyncSuccessRate.value : liveCounts.syncRate}
                delta={isDemo ? demoKpis.crmSyncSuccessRate.delta : "HubSpot verified"}
                deltaTone={isDemo ? demoKpis.crmSyncSuccessRate.tone : "positive"}
                icon={<CheckCircle2 className="h-5 w-5" />}
              />
            </div>
          </section>

          {/* ANALYTICS SECTION */}
          <section aria-label="Pipeline analytics" className="space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="font-heading text-lg font-bold text-[#1C1917]">
                Pipeline &amp; Intelligence Analytics
              </h2>
              <span className="flex items-center gap-1.5 text-xs text-[#78716C]">
                <Activity className="h-3.5 w-3.5 text-[#F97316]" />
                Deterministic rules + structured AI signals
              </span>
            </div>

            <div className="grid gap-5 lg:grid-cols-2">
              <LeadQualificationChart dateRange={dateRange} />
              <AccountAcquisitionChart />
            </div>

            <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
              <IcpDistributionChart />
              <BuyingSignalsChart />
              <CrmSyncOverviewChart />
            </div>
          </section>

          {/* OPERATIONAL PANELS */}
          <section
            aria-label="Agent activity, approvals, and automations"
            className="grid gap-6 xl:grid-cols-12"
          >
            <div className="xl:col-span-5">
              <AgentActivityPanel events={liveEvents} isDemo={isDemo} />
            </div>
            <div className="xl:col-span-7 grid gap-6">
              <PendingApprovalsPanel
                accounts={isDemo ? DEMO_ACCOUNTS : livePendingApprovals}
                onInspect={(acc) =>
                  isDemo ? setSelectedAccount(acc) : navigate("/approvals")
                }
              />
              <AutomationPanel
                workflows={liveWorkflows}
                executions={liveExecutions}
                isDemo={isDemo}
              />
            </div>
          </section>
        </>
      )}

      {/* ACCOUNT REVIEW DRAWER */}
      <Drawer
        open={Boolean(selectedAccount)}
        onClose={() => setSelectedAccount(null)}
        title={selectedAccount?.name ?? ""}
        subtitle={
          selectedAccount
            ? `${selectedAccount.domain} · ${selectedAccount.industry} · ${selectedAccount.employees} employees`
            : undefined
        }
        footer={
          <>
            <Button
              variant="danger"
              onClick={() =>
                pushToast({
                  variant: "warning",
                  title: "Demo Mode — Read Only",
                  description: "Rejecting records requires an authenticated Clerk workspace.",
                })
              }
            >
              Reject
            </Button>
            <Button
              onClick={() =>
                pushToast({
                  variant: "info",
                  title: "Demo Mode — Read Only",
                  description: "Approving records for HubSpot sync requires a real workspace.",
                })
              }
            >
              Approve for HubSpot
            </Button>
          </>
        }
      >
        {selectedAccount && (
          <div className="space-y-6">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge variant="brand">
                ICP {selectedAccount.icpScore} · Tier {selectedAccount.icpTier}
              </StatusBadge>
              <StatusBadge variant="warning">Pending Human Review</StatusBadge>
            </div>

            <div>
              <h4 className="font-heading text-sm font-bold text-[#1C1917]">
                Claude AI Executive Summary
              </h4>
              <p className="mt-1.5 text-sm leading-relaxed text-[#78716C]">
                {selectedAccount.executiveSummary}
              </p>
            </div>

            <div className="rounded-xl border border-[#FDBA74]/60 bg-[#FFF7ED] p-3.5">
              <p className="text-xs font-semibold text-[#EA580C]">Top Buying Signal</p>
              <p className="mt-1 text-sm font-medium text-[#1C1917]">
                {selectedAccount.topSignal}
              </p>
              <p className="mt-0.5 text-xs capitalize text-[#78716C]">
                Confidence: {selectedAccount.signalConfidence}
              </p>
            </div>

            <div>
              <h4 className="font-heading text-sm font-bold text-[#1C1917]">
                Deterministic ICP Breakdown
              </h4>
              <div className="mt-2 space-y-2">
                {selectedAccount.icpBreakdown.map((rule) => (
                  <div
                    key={rule.rule}
                    className="flex items-center justify-between rounded-lg border border-[#E7E5E4] px-3 py-2 text-xs"
                  >
                    <span className="font-medium text-[#1C1917]">{rule.rule}</span>
                    <StatusBadge variant={rule.matched ? "success" : "neutral"} dot={false}>
                      +{rule.points} pts
                    </StatusBadge>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </Drawer>

      {/* IMPORT PROSPECTS MODAL (DEMO PREVIEW) */}
      <Modal
        open={importModalOpen}
        onClose={() => setImportModalOpen(false)}
        title="Import Prospects (CSV / XLSX)"
        description="Files are uploaded to Cloudflare R2 and normalized by Celery workers."
        footer={
          <>
            <Button variant="outline" onClick={() => setImportModalOpen(false)}>
              Cancel
            </Button>
            <Button
              leftIcon={<Upload className="h-4 w-4" />}
              onClick={() => {
                setImportModalOpen(false);
                pushToast({
                  variant: "info",
                  title: "Demo Mode — Read Only",
                  description: `Upload of "${importBatchName}" is disabled in public demo mode.`,
                });
              }}
            >
              Upload &amp; Map Columns
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <Input
            label="Import Batch Label"
            value={importBatchName}
            onChange={(e) => setImportBatchName(e.target.value)}
          />
          <div className="flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-[#E7E5E4] bg-[#FFF7ED]/50 p-6 text-center">
            <FileSpreadsheet className="h-8 w-8 text-[#F97316]" />
            <p className="mt-2 text-sm font-medium text-[#1C1917]">
              Drop a .csv or .xlsx prospect file here
            </p>
            <p className="mt-1 text-xs text-[#78716C]">
              Max 10 MB · Automatic domain &amp; email normalization
            </p>
          </div>
        </div>
      </Modal>

      {/* START AI RESEARCH MODAL */}
      <Modal
        open={researchModalOpen}
        onClose={() => setResearchModalOpen(false)}
        title="Start AI Research (Claude)"
        description="Select accounts to enrich with Pydantic-validated buying signals. Records still require human approval."
        footer={
          <>
            <Button variant="outline" onClick={() => setResearchModalOpen(false)}>
              Cancel
            </Button>
            <Button
              leftIcon={<Sparkles className="h-4 w-4" />}
              loading={submittingResearch}
              disabled={selectedResearchIds.length === 0 || submittingResearch}
              onClick={() => void handleStartResearch()}
            >
              Queue {selectedResearchIds.length} Account(s)
            </Button>
          </>
        }
      >
        <div className="max-h-64 space-y-2 overflow-y-auto">
          {researchCandidateList.map((acc) => {
            const checked = selectedResearchIds.includes(acc.id);
            return (
              <label
                key={acc.id}
                className="flex cursor-pointer items-center justify-between rounded-xl border border-[#E7E5E4] px-3.5 py-2.5 hover:bg-[#FFF7ED]/60"
              >
                <div className="flex items-center gap-3">
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => toggleResearchTarget(acc.id)}
                    className="h-4 w-4 rounded border-[#D6D3D1] accent-[#F97316]"
                  />
                  <div>
                    <p className="text-sm font-semibold text-[#1C1917]">{acc.name}</p>
                    <p className="text-xs text-[#78716C]">{acc.domain}</p>
                  </div>
                </div>
                <StatusBadge variant="brand" dot={false}>
                  ICP {acc.icpScore}
                </StatusBadge>
              </label>
            );
          })}
        </div>
      </Modal>
    </div>
  );
}
