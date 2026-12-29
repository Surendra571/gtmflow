import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  ChevronDown,
  ChevronUp,
  Cpu,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Dropdown,
  EmptyState,
  ErrorState,
  PageHeader,
  Pagination,
  SearchField,
  SkeletonTable,
  StatusBadge,
} from "@/components/ui";
import { useAuthSession } from "@/app/AuthSessionContext";
import { AGENT_ACTIVITY_EVENTS } from "@/data/demo/dashboardDemoData";
import { ApiClientError } from "@/services/apiClient";
import { gtmflowApi, type ActivityEventDto } from "@/services/gtmflowApi";

export function ActivityCenterPage() {
  const { token, organizationId, isDemo } = useAuthSession();

  const [search, setSearch] = useState("");
  const [eventTypeFilter, setEventTypeFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [page, setPage] = useState(1);
  const [autoPoll, setAutoPoll] = useState(false);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const [events, setEvents] = useState<ActivityEventDto[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pageSize = 15;

  const loadActivity = useCallback(async () => {
    if (isDemo) {
      const q = search.toLowerCase();
      const mapped: ActivityEventDto[] = AGENT_ACTIVITY_EVENTS.map((e) => ({
        id: e.id,
        organization_id: "demo-org",
        event_type: e.type,
        title: e.title,
        description: e.description,
        account_id: null,
        account_name: e.accountName,
        contact_id: null,
        actor_type: "ai_agent",
        actor_id: null,
        job_id: "demo-job",
        status: e.status,
        metadata: { demo: true, statusLabel: e.statusLabel },
        created_at: e.timestamp,
      })).filter((e) => {
        const mSearch =
          e.title.toLowerCase().includes(q) ||
          (e.account_name ?? "").toLowerCase().includes(q) ||
          e.description.toLowerCase().includes(q);
        const mType = eventTypeFilter === "all" || e.event_type === eventTypeFilter;
        const mStatus = statusFilter === "all" || e.status === statusFilter;
        return mSearch && mType && mStatus;
      });
      setEvents(mapped);
      setTotal(mapped.length);
      setTotalPages(1);
      setError(null);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const resp = await gtmflowApi.listActivityEvents(
        {
          page,
          page_size: pageSize,
          event_type: eventTypeFilter !== "all" ? eventTypeFilter : undefined,
          status: statusFilter !== "all" ? statusFilter : undefined,
          search: search || undefined,
        },
        { token, organizationId }
      );
      setEvents(resp.items);
      setTotal(resp.total);
      setTotalPages(resp.total_pages);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load activity events.");
      setEvents([]);
    } finally {
      setLoading(false);
    }
  }, [isDemo, token, organizationId, page, eventTypeFilter, statusFilter, search]);

  useEffect(() => {
    void loadActivity();
  }, [loadActivity]);

  useEffect(() => {
    if (!autoPoll || isDemo) return;
    const id = setInterval(() => void loadActivity(), 10000);
    return () => clearInterval(id);
  }, [autoPoll, isDemo, loadActivity]);

  function badgeVariant(status: string) {
    if (status === "success") return "success" as const;
    if (status === "warning") return "warning" as const;
    if (status === "failed" || status === "error") return "error" as const;
    if (status === "running" || status === "brand") return "brand" as const;
    return "info" as const;
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Activity Center"
        description="Real-time audit and agent execution timeline for imports, scoring, AI research, and CRM sync."
        badge={<StatusBadge variant="brand">{total} events</StatusBadge>}
        actions={
          <div className="flex items-center gap-2">
            {!isDemo && (
              <Button
                variant={autoPoll ? "primary" : "outline"}
                size="sm"
                onClick={() => setAutoPoll((p) => !p)}
              >
                {autoPoll ? "Live Polling: ON" : "Live Polling: OFF"}
              </Button>
            )}
            <Button
              variant="outline"
              size="sm"
              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
              onClick={() => void loadActivity()}
            >
              Refresh
            </Button>
          </div>
        }
      />

      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="w-full lg:w-80">
          <SearchField
            value={search}
            onValueChange={(v) => {
              setSearch(v);
              setPage(1);
            }}
            placeholder="Search events or descriptions..."
          />
        </div>
        <div className="flex flex-wrap gap-2.5">
          <div className="w-52">
            <Dropdown
              value={eventTypeFilter}
              onChange={(v) => {
                setEventTypeFilter(v);
                setPage(1);
              }}
              options={[
                { value: "all", label: "All Event Types" },
                { value: "import_started", label: "Import Started" },
                { value: "import_completed", label: "Import Completed" },
                { value: "duplicate_detection", label: "Duplicate Detection" },
                { value: "enrichment_started", label: "Enrichment Started" },
                { value: "enrichment_completed", label: "Enrichment Completed" },
                { value: "icp_scoring", label: "ICP Scoring" },
                { value: "research_started", label: "Research Started" },
                { value: "research_completed", label: "Research Completed" },
                { value: "background_task_retried", label: "Task Retried" },
              ]}
            />
          </div>
          <div className="w-40">
            <Dropdown
              value={statusFilter}
              onChange={(v) => {
                setStatusFilter(v);
                setPage(1);
              }}
              options={[
                { value: "all", label: "All Statuses" },
                { value: "success", label: "Success" },
                { value: "running", label: "Running" },
                { value: "warning", label: "Warning" },
                { value: "failed", label: "Failed" },
                { value: "info", label: "Info" },
              ]}
            />
          </div>
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Event Timeline</CardTitle>
        </CardHeader>
        <CardContent>
          {loading ? (
            <SkeletonTable rows={5} />
          ) : error ? (
            <ErrorState title="Failed to load activity" message={error} onRetry={loadActivity} />
          ) : events.length === 0 ? (
            <EmptyState
              icon={<Activity className="h-6 w-6" />}
              title="No activity events yet"
              description="Events appear automatically as you import prospects, enrich accounts, run ICP scoring, or trigger Claude AI research."
            />
          ) : (
            <ol className="relative space-y-5 border-l-2 border-[#FFEDD5] pl-6 ml-3">
              {events.map((evt) => {
                const expanded = expandedId === evt.id;
                return (
                  <li key={evt.id} className="relative">
                    <span className="absolute -left-[33px] top-1 flex h-6 w-6 items-center justify-center rounded-full border border-[#FDBA74] bg-[#FFF7ED] text-[#F97316] shadow-sm">
                      <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                    </span>

                    <div className="rounded-xl border border-[#E7E5E4] bg-white p-4 transition-colors hover:border-[#FDBA74]">
                      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                        <div className="space-y-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-semibold text-sm text-[#1C1917]">{evt.title}</span>
                            {evt.account_name && (
                              <StatusBadge variant="brand" dot={false}>
                                {evt.account_name}
                              </StatusBadge>
                            )}
                            <span className="text-[11px] font-mono text-[#78716C]">
                              {evt.event_type}
                            </span>
                          </div>
                          <p className="text-xs text-[#78716C]">{evt.description}</p>
                        </div>

                        <div className="flex items-center gap-2 shrink-0">
                          <StatusBadge variant={badgeVariant(evt.status)}>{evt.status}</StatusBadge>
                          <span className="text-[11px] text-[#78716C]">{evt.created_at}</span>
                          <button
                            type="button"
                            onClick={() => setExpandedId(expanded ? null : evt.id)}
                            aria-label="Toggle event details"
                            className="rounded-lg p-1 text-[#78716C] hover:bg-[#FFF7ED] hover:text-[#1C1917]"
                          >
                            {expanded ? (
                              <ChevronUp className="h-4 w-4" />
                            ) : (
                              <ChevronDown className="h-4 w-4" />
                            )}
                          </button>
                        </div>
                      </div>

                      {expanded && (
                        <div className="mt-3 border-t border-[#E7E5E4] pt-3 space-y-2 text-xs">
                          <div className="flex flex-wrap items-center gap-4 text-[#78716C]">
                            <span>Actor: {evt.actor_type}</span>
                            {evt.job_id && (
                              <Link
                                to="/jobs"
                                className="inline-flex items-center gap-1 font-medium text-[#EA580C] hover:underline"
                              >
                                <Cpu className="h-3.5 w-3.5" />
                                <span>View Job ({evt.job_id.slice(0, 8)})</span>
                              </Link>
                            )}
                          </div>
                          {evt.metadata && (
                            <pre className="overflow-x-auto rounded-lg bg-[#FAFAF9] p-2.5 font-mono text-[11px] text-[#1C1917]">
                              {JSON.stringify(evt.metadata, null, 2)}
                            </pre>
                          )}
                        </div>
                      )}
                    </div>
                  </li>
                );
              })}
            </ol>
          )}
        </CardContent>
      </Card>

      <Pagination
        page={page}
        totalPages={totalPages}
        totalItems={total}
        pageSize={pageSize}
        onPageChange={setPage}
      />
    </div>
  );
}
