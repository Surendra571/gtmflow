import { useCallback, useEffect, useMemo, useState } from "react";
import { Activity, History, RefreshCw } from "lucide-react";
import {
  Button,
  Card,
  CardContent,
  DataTable,
  EmptyState,
  ErrorState,
  PageHeader,
  SearchField,
  SkeletonTable,
  StatusBadge,
  Tabs,
  type TableColumn,
} from "@/components/ui";
import { useAuthSession } from "@/app/AuthSessionContext";
import { DEMO_AUDIT_LOGS } from "@/data/demo/pagesDemoData";
import { ApiClientError } from "@/services/apiClient";
import {
  gtmflowApi,
  type AuditLogDto,
  type MonitoringSummaryDto,
} from "@/services/gtmflowApi";

export function AuditLogsPage() {
  const { token, organizationId, isDemo } = useAuthSession();
  const [tab, setTab] = useState("all");
  const [search, setSearch] = useState("");
  const [logs, setLogs] = useState<AuditLogDto[]>([]);
  const [monitoring, setMonitoring] = useState<MonitoringSummaryDto | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAuditAndMonitoring = useCallback(async () => {
    if (isDemo) {
      setLogs(
        DEMO_AUDIT_LOGS.map((d) => ({
          id: d.id,
          organization_id: "demo-org",
          actor_user_id: null,
          actor_email: d.actor,
          actor_type: "user",
          action: d.action,
          resource_type: d.resource,
          resource_id: null,
          metadata_json: { detail: d.detail, category: d.category },
          ip_address: null,
          created_at: d.timestamp,
        }))
      );
      setMonitoring(null);
      return;
    }

    setLoading(true);
    setError(null);
    const ctx = { token, organizationId, isDemo };
    try {
      const [auditRes, monRes] = await Promise.all([
        gtmflowApi.listAuditLogs({ category: tab, search, page: 1, page_size: 50 }, ctx),
        gtmflowApi.getMonitoringSummary(ctx),
      ]);
      setLogs(auditRes.items);
      setMonitoring(monRes);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load audit logs.");
    } finally {
      setLoading(false);
    }
  }, [isDemo, organizationId, search, tab, token]);

  useEffect(() => {
    void loadAuditAndMonitoring();
  }, [loadAuditAndMonitoring]);

  const filtered = useMemo(() => {
    if (!isDemo) return logs;
    const q = search.toLowerCase();
    return logs.filter((log) => {
      const cat = String(log.metadata_json?.category ?? "");
      const matchesTab = tab === "all" || cat === tab;
      const matchesSearch =
        log.action.toLowerCase().includes(q) ||
        log.resource_type.toLowerCase().includes(q) ||
        (log.actor_email ?? "").toLowerCase().includes(q);
      return matchesTab && matchesSearch;
    });
  }, [isDemo, logs, search, tab]);

  const columns: TableColumn<AuditLogDto>[] = [
    {
      key: "actor",
      header: "Actor",
      render: (r) => (
        <span className="font-medium text-xs">{r.actor_email ?? r.actor_type}</span>
      ),
    },
    {
      key: "action",
      header: "Action",
      render: (r) => <code className="font-mono text-xs text-[#EA580C]">{r.action}</code>,
    },
    {
      key: "resource",
      header: "Resource",
      render: (r) => (
        <span className="font-semibold text-xs">
          {r.resource_type}
          {r.resource_id ? `:${r.resource_id.slice(0, 8)}` : ""}
        </span>
      ),
    },
    {
      key: "detail",
      header: "Details (Redacted)",
      render: (r) => (
        <span className="text-xs text-[#78716C]">
          {(r.metadata_json?.detail as string | undefined) ??
            (r.metadata_json ? JSON.stringify(r.metadata_json) : "—")}
        </span>
      ),
    },
    {
      key: "created_at",
      header: "Timestamp",
      render: (r) => (
        <span className="text-xs text-[#78716C]">
          {isDemo ? r.created_at : new Date(r.created_at).toLocaleString()}
        </span>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Audit Logs & Monitoring"
        description="Immutable security, human approval, record change, and integration audit trail."
        badge={<StatusBadge variant="neutral">Immutable · Tenant Scoped</StatusBadge>}
        actions={
          !isDemo ? (
            <Button
              variant="outline"
              size="sm"
              leftIcon={<RefreshCw className="h-4 w-4" />}
              onClick={() => void loadAuditAndMonitoring()}
            >
              Refresh
            </Button>
          ) : undefined
        }
      />

      {error && <ErrorState message={error} onRetry={() => void loadAuditAndMonitoring()} />}

      {monitoring && !isDemo && (
        <Card>
          <CardContent className="flex flex-wrap items-center justify-between gap-4 py-4">
            <div className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#FFEDD5] text-[#F97316]">
                <Activity className="h-4 w-4" />
              </div>
              <div className="space-y-0.5">
                <div className="text-sm font-semibold text-[#1C1917]">
                  Operational Monitoring Summary
                </div>
                <div className="text-xs text-[#78716C]">
                  API: {monitoring.api_status} · DB: {monitoring.database_status} · Jobs:{" "}
                  {monitoring.jobs.completed ?? 0} ok / {monitoring.jobs.dead_letter ?? 0} dead-letter ·
                  CRM Sync Failures: {monitoring.crm_sync.failed} · AI Avg Latency:{" "}
                  {monitoring.ai_research.avg_latency_ms}ms ({monitoring.ai_research.total_tokens}{" "}
                  tokens)
                </div>
              </div>
            </div>
            <StatusBadge
              variant={monitoring.integration_errors.length > 0 ? "warning" : "success"}
            >
              {monitoring.integration_errors.length} integration errors
            </StatusBadge>
          </CardContent>
        </Card>
      )}

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <Tabs
          items={[
            { id: "all", label: "All Events" },
            { id: "user", label: "User Activity" },
            { id: "record", label: "Record Changes" },
            { id: "approval", label: "Approval Events" },
            { id: "integration", label: "Integration Events" },
          ]}
          activeId={tab}
          onChange={setTab}
        />
        <div className="w-full sm:w-64">
          <SearchField
            value={search}
            onValueChange={setSearch}
            placeholder="Search actor or action..."
          />
        </div>
      </div>

      {loading ? (
        <SkeletonTable rows={5} />
      ) : (
        <DataTable
          columns={columns}
          data={filtered}
          rowKey={(r) => r.id}
          emptyState={
            <EmptyState
              icon={<History className="h-6 w-6" />}
              title="No matching audit events"
              description="Adjust your category tab or search query."
            />
          }
        />
      )}
    </div>
  );
}
