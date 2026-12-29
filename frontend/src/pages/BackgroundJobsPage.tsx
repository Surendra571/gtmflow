import { useCallback, useEffect, useState } from "react";
import { Activity, AlertCircle, Cpu, RefreshCw } from "lucide-react";
import {
  Button,
  Card,
  CardContent,
  DataTable,
  Drawer,
  EmptyState,
  ErrorState,
  PageHeader,
  SkeletonTable,
  StatusBadge,
  Tabs,
  useToast,
  type TableColumn,
} from "@/components/ui";
import { useAuthSession } from "@/app/AuthSessionContext";
import { DEMO_BACKGROUND_JOBS } from "@/data/demo/pagesDemoData";
import { ApiClientError } from "@/services/apiClient";
import {
  gtmflowApi,
  type BackgroundJobDto,
  type WorkerHealthDto,
} from "@/services/gtmflowApi";

export function BackgroundJobsPage() {
  const { pushToast } = useToast();
  const { token, organizationId, isDemo } = useAuthSession();

  const [tab, setTab] = useState("all");
  const [jobs, setJobs] = useState<BackgroundJobDto[]>([]);
  const [health, setHealth] = useState<WorkerHealthDto | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [retryingId, setRetryingId] = useState<string | null>(null);
  const [selectedJob, setSelectedJob] = useState<BackgroundJobDto | null>(null);

  const loadJobs = useCallback(async () => {
    if (isDemo) {
      setJobs(
        DEMO_BACKGROUND_JOBS.map((j) => ({
          id: j.id,
          organization_id: "demo-org",
          celery_task_id: j.celeryTaskId,
          job_type: j.type,
          target_type: "account",
          target_id: null,
          status: j.status,
          progress: j.progress,
          error_message: j.errorMessage ?? null,
          correlation_id: `demo_${j.id}`,
          idempotency_key: null,
          attempt: 1,
          max_retries: 3,
          dead_letter: false,
          failure_type: null,
          metadata_json: { target: j.target, started_label: j.startedAt },
          started_at: null,
          finished_at: null,
          created_at: j.startedAt,
          updated_at: j.startedAt,
        }))
      );
      setHealth({
        status: "demo",
        redis_reachable: false,
        redis_error: null,
        active_workers: [],
        worker_count: 0,
        queue_counts: {
          queued: DEMO_BACKGROUND_JOBS.filter((j) => j.status === "queued").length,
          running: DEMO_BACKGROUND_JOBS.filter((j) => j.status === "running").length,
          completed: DEMO_BACKGROUND_JOBS.filter((j) => j.status === "completed").length,
          failed: DEMO_BACKGROUND_JOBS.filter((j) => j.status === "failed").length,
          dead_letter: 0,
        },
        outbox_pending: 0,
        outbox_dead_letter: 0,
        checked_at: new Date().toISOString(),
      });
      return;
    }

    setLoading(true);
    setError(null);
    const ctx = { token, organizationId, isDemo };
    try {
      const [jobsRes, healthRes] = await Promise.all([
        gtmflowApi.listBackgroundJobs({ page: 1, page_size: 50 }, ctx),
        gtmflowApi.getWorkerHealth(ctx),
      ]);
      setJobs(jobsRes.items);
      setHealth(healthRes);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to load background jobs."
      );
    } finally {
      setLoading(false);
    }
  }, [isDemo, organizationId, token]);

  useEffect(() => {
    void loadJobs();
  }, [loadJobs]);

  async function handleRetry(job: BackgroundJobDto) {
    if (isDemo) {
      pushToast({
        variant: "info",
        title: "Demo Mode — Read Only",
        description: `Retrying Celery task ${job.celery_task_id} requires a live worker.`,
      });
      return;
    }
    setRetryingId(job.id);
    try {
      const ctx = { token, organizationId, isDemo };
      const updated = await gtmflowApi.retryBackgroundJob(job.id, ctx);
      pushToast({
        variant: "success",
        title: "Job Re-Queued",
        description: `Task ${updated.celery_task_id} queued for retry.`,
      });
      if (selectedJob?.id === job.id) {
        setSelectedJob(updated);
      }
      void loadJobs();
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Retry Failed",
        description: err instanceof ApiClientError ? err.message : "Could not retry job.",
      });
    } finally {
      setRetryingId(null);
    }
  }

  const filtered =
    tab === "all"
      ? jobs
      : tab === "failed"
        ? jobs.filter((j) => j.status === "failed" || j.status === "dead_letter")
        : jobs.filter((j) => j.status === tab);

  const columns: TableColumn<BackgroundJobDto>[] = [
    {
      key: "job_type",
      header: "Job Type",
      render: (r) => <code className="font-mono text-xs font-semibold">{r.job_type}</code>,
    },
    {
      key: "target",
      header: "Target / Correlation",
      render: (r) => (
        <div className="space-y-0.5">
          <div className="text-sm font-medium text-[#1C1917]">
            {(r.metadata_json?.target as string | undefined) ??
              (r.target_type ? `${r.target_type}:${r.target_id?.slice(0, 8) ?? ""}` : r.celery_task_id.slice(0, 10))}
          </div>
          {r.correlation_id && (
            <div className="font-mono text-[11px] text-[#78716C]">{r.correlation_id}</div>
          )}
        </div>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (r) => (
        <StatusBadge
          variant={
            r.status === "completed"
              ? "success"
              : r.status === "failed" || r.status === "dead_letter"
                ? "error"
                : r.status === "running" || r.status === "retrying"
                  ? "brand"
                  : "neutral"
          }
        >
          {r.status}
        </StatusBadge>
      ),
    },
    {
      key: "progress",
      header: "Progress / Attempts",
      render: (r) => (
        <span className="text-xs font-medium">
          {r.progress}% · {r.attempt}/{r.max_retries}
        </span>
      ),
    },
    {
      key: "created_at",
      header: "Created",
      render: (r) => (
        <span className="text-xs text-[#78716C]">
          {isDemo ? r.created_at : new Date(r.created_at).toLocaleString()}
        </span>
      ),
    },
    {
      key: "actions",
      header: "Actions",
      align: "right",
      render: (r) =>
        r.status === "failed" || r.status === "dead_letter" ? (
          <Button
            size="sm"
            variant="outline"
            loading={retryingId === r.id}
            leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
            onClick={(e) => {
              e.stopPropagation();
              void handleRetry(r);
            }}
          >
            Retry
          </Button>
        ) : null,
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Background Jobs"
        description="Celery + Redis asynchronous task queue visibility, dead-letter handling, and retry controls."
        badge={<StatusBadge variant="brand">{jobs.length} tasks</StatusBadge>}
        actions={
          !isDemo ? (
            <Button
              variant="outline"
              size="sm"
              leftIcon={<RefreshCw className="h-4 w-4" />}
              onClick={() => void loadJobs()}
            >
              Refresh
            </Button>
          ) : undefined
        }
      />

      {error && <ErrorState message={error} onRetry={() => void loadJobs()} />}

      {health && !isDemo && (
        <Card>
          <CardContent className="flex flex-wrap items-center justify-between gap-4 py-4">
            <div className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#FFEDD5] text-[#F97316]">
                <Activity className="h-4 w-4" />
              </div>
              <div>
                <div className="text-sm font-semibold text-[#1C1917]">
                  Worker Cluster Health
                </div>
                <div className="text-xs text-[#78716C]">
                  Redis: {health.redis_reachable ? "Connected" : "Unreachable"} · Active
                  Workers: {health.worker_count} · Outbox Pending: {health.outbox_pending} ·
                  Dead-Letter Jobs: {health.queue_counts.dead_letter ?? 0}
                </div>
              </div>
            </div>
            <StatusBadge variant={health.status === "healthy" ? "success" : "warning"}>
              {health.status}
            </StatusBadge>
          </CardContent>
        </Card>
      )}

      <Tabs
        items={[
          { id: "all", label: "All Jobs", badge: jobs.length },
          { id: "queued", label: "Queued", badge: jobs.filter((j) => j.status === "queued").length },
          { id: "running", label: "Running", badge: jobs.filter((j) => j.status === "running").length },
          { id: "retrying", label: "Retrying", badge: jobs.filter((j) => j.status === "retrying").length },
          { id: "completed", label: "Completed", badge: jobs.filter((j) => j.status === "completed").length },
          {
            id: "failed",
            label: "Failed / Dead-Letter",
            badge: jobs.filter((j) => j.status === "failed" || j.status === "dead_letter").length,
          },
        ]}
        activeId={tab}
        onChange={setTab}
      />

      {loading ? (
        <SkeletonTable rows={5} />
      ) : (
        <DataTable
          columns={columns}
          data={filtered}
          rowKey={(r) => r.id}
          onRowClick={setSelectedJob}
          emptyState={
            <EmptyState
              icon={<Cpu className="h-6 w-6" />}
              title="No jobs in this state"
              description="Select another job status tab or trigger a background operation."
            />
          }
        />
      )}

      <Drawer
        open={Boolean(selectedJob)}
        onClose={() => setSelectedJob(null)}
        title={selectedJob ? `Task ${selectedJob.celery_task_id}` : ""}
        subtitle={
          selectedJob
            ? `${selectedJob.job_type} · Correlation ${selectedJob.correlation_id ?? "n/a"}`
            : undefined
        }
      >
        {selectedJob && (
          <div className="space-y-4 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge
                variant={
                  selectedJob.status === "failed" || selectedJob.status === "dead_letter"
                    ? "error"
                    : selectedJob.status === "completed"
                      ? "success"
                      : "brand"
                }
              >
                {selectedJob.status} ({selectedJob.progress}%)
              </StatusBadge>
              {selectedJob.dead_letter && (
                <StatusBadge variant="error">Dead-Lettered</StatusBadge>
              )}
            </div>

            <div className="rounded-xl border border-[#E7E5E4] bg-[#FFF7ED]/50 p-3 text-xs space-y-1">
              <div>
                <span className="font-semibold">Attempts:</span> {selectedJob.attempt} /{" "}
                {selectedJob.max_retries}
              </div>
              {selectedJob.idempotency_key && (
                <div>
                  <span className="font-semibold">Idempotency Key:</span>{" "}
                  <code className="font-mono">{selectedJob.idempotency_key}</code>
                </div>
              )}
              {selectedJob.failure_type && (
                <div>
                  <span className="font-semibold">Failure Type:</span>{" "}
                  <code className="font-mono">{selectedJob.failure_type}</code>
                </div>
              )}
            </div>

            {selectedJob.error_message ? (
              <div className="rounded-xl border border-[#FCA5A5] bg-[#FEF2F2] p-4 space-y-1">
                <div className="flex items-center gap-2 font-semibold text-[#DC2626]">
                  <AlertCircle className="h-4 w-4" />
                  <span>Failure Reason</span>
                </div>
                <p className="text-xs text-[#1C1917]">{selectedJob.error_message}</p>
              </div>
            ) : (
              <p className="text-[#78716C]">No errors reported for this task.</p>
            )}

            {(selectedJob.status === "failed" || selectedJob.status === "dead_letter") && (
              <Button
                variant="primary"
                size="sm"
                loading={retryingId === selectedJob.id}
                leftIcon={<RefreshCw className="h-4 w-4" />}
                onClick={() => void handleRetry(selectedJob)}
              >
                Retry Job
              </Button>
            )}
          </div>
        )}
      </Drawer>
    </div>
  );
}
