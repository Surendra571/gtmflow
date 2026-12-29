import { useCallback, useEffect, useState } from "react";
import { Pause, Play, Plus, RefreshCw, Trash2, Workflow } from "lucide-react";
import {
  Button,
  DataTable,
  Drawer,
  Dropdown,
  EmptyState,
  ErrorState,
  Input,
  Modal,
  PageHeader,
  SkeletonTable,
  StatusBadge,
  Tabs,
  useToast,
  type TableColumn,
} from "@/components/ui";
import { useAuthSession } from "@/app/AuthSessionContext";
import {
  AUTOMATION_EXECUTIONS,
  AUTOMATION_WORKFLOWS,
} from "@/data/demo/dashboardDemoData";
import { ApiClientError } from "@/services/apiClient";
import {
  gtmflowApi,
  type AutomationExecutionDto,
  type WorkflowDto,
} from "@/services/gtmflowApi";

const TRIGGER_OPTIONS = [
  { value: "new_account_imported", label: "New Account Imported" },
  { value: "new_contact_imported", label: "New Contact Imported" },
  { value: "enrichment_completed", label: "Enrichment Completed" },
  { value: "high_icp_score_reached", label: "High ICP Score Reached" },
  { value: "buying_signal_detected", label: "Buying Signal Detected" },
  { value: "ai_research_completed", label: "AI Research Completed" },
  { value: "approval_granted", label: "Approval Granted" },
  { value: "scheduled_execution", label: "Scheduled Execution" },
];

const ACTION_OPTIONS = [
  { value: "normalize_record", label: "Normalize Record" },
  { value: "deduplicate_record", label: "Deduplicate Record" },
  { value: "enrich_account", label: "Enrich Account" },
  { value: "calculate_icp_score", label: "Calculate ICP Score" },
  { value: "start_ai_research", label: "Start AI Research" },
  { value: "create_approval_request", label: "Create Approval Request" },
  { value: "send_notification", label: "Send Notification" },
  { value: "request_crm_sync", label: "Request CRM Sync (Human-Gated)" },
];

export function AutomationsPage() {
  const { pushToast } = useToast();
  const { token, organizationId, isDemo } = useAuthSession();

  const [tab, setTab] = useState("workflows");
  const [workflows, setWorkflows] = useState<WorkflowDto[]>([]);
  const [executions, setExecutions] = useState<AutomationExecutionDto[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [selectedWorkflow, setSelectedWorkflow] = useState<WorkflowDto | null>(null);
  const [selectedExecution, setSelectedExecution] = useState<AutomationExecutionDto | null>(null);

  const [createOpen, setCreateOpen] = useState(false);
  const [newName, setNewName] = useState("");
  const [newTrigger, setNewTrigger] = useState("new_account_imported");
  const [condField, setCondField] = useState("hq_country");
  const [condValue, setCondValue] = useState("");
  const [stepTypes, setStepTypes] = useState<string[]>([
    "normalize_record",
    "calculate_icp_score",
  ]);

  const loadAutomations = useCallback(async () => {
    if (isDemo) {
      setWorkflows(
        AUTOMATION_WORKFLOWS.map((w) => ({
          id: w.id,
          organization_id: "demo-org",
          name: w.name,
          trigger_type: w.trigger,
          conditions: [],
          retry_policy: { max_retries: 3, backoff_base_seconds: 2 },
          is_active: w.status === "active",
          steps: [{ id: "s1", step_order: 1, step_type: "normalize_record", config_json: {} }],
          created_at: "Today",
        }))
      );
      setExecutions(
        AUTOMATION_EXECUTIONS.map((e) => ({
          id: e.id,
          workflow_id: "wf-1",
          workflow_name: e.workflowName,
          account_id: null,
          account_name: e.accountName,
          status: e.status === "succeeded" ? "completed" : "failed",
          step_results: [],
          error_message: e.errorDetail ?? null,
          started_at: e.timestamp,
          finished_at: e.timestamp,
          created_at: e.timestamp,
        }))
      );
      setError(null);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const [wfs, execs] = await Promise.all([
        gtmflowApi.listWorkflows({ token, organizationId }),
        gtmflowApi.listAutomationExecutions({ token, organizationId }),
      ]);
      setWorkflows(wfs);
      setExecutions(execs);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load automations.");
    } finally {
      setLoading(false);
    }
  }, [isDemo, token, organizationId]);

  useEffect(() => {
    void loadAutomations();
  }, [loadAutomations]);

  async function handleCreateWorkflow() {
    if (isDemo) {
      pushToast({
        variant: "info",
        title: "Demo Mode — Read Only",
        description: "Creating workflows requires an authenticated administrator workspace.",
      });
      setCreateOpen(false);
      return;
    }
    try {
      await gtmflowApi.createWorkflow(
        {
          name: newName,
          trigger_type: newTrigger,
          conditions: condValue.trim()
            ? [{ field: condField, op: "eq", value: condValue.trim() }]
            : [],
          steps: stepTypes.map((s) => ({ step_type: s })),
        },
        { token, organizationId }
      );
      setCreateOpen(false);
      setNewName("");
      setCondValue("");
      pushToast({ variant: "success", title: "Workflow created" });
      await loadAutomations();
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Create failed",
        description: err instanceof ApiClientError ? err.message : "Request failed",
      });
    }
  }

  async function handleToggle(wf: WorkflowDto) {
    if (isDemo) {
      pushToast({
        variant: "info",
        title: "Demo Mode — Read Only",
        description: "Pausing/resuming workflows requires an authenticated workspace.",
      });
      return;
    }
    try {
      await gtmflowApi.toggleWorkflowStatus(wf.id, !wf.is_active, { token, organizationId });
      await loadAutomations();
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Status update failed",
        description: err instanceof ApiClientError ? err.message : "Request failed",
      });
    }
  }

  const wfColumns: TableColumn<WorkflowDto>[] = [
    {
      key: "name",
      header: "Workflow",
      render: (r) => (
        <div className="flex items-center gap-2.5">
          <Workflow className="h-4 w-4 text-[#F97316]" />
          <span className="font-semibold text-[#1C1917]">{r.name}</span>
        </div>
      ),
    },
    { key: "trigger_type", header: "Trigger", render: (r) => <span className="text-xs text-[#78716C]">{r.trigger_type}</span> },
    { key: "steps", header: "Steps", render: (r) => <span className="text-xs">{r.steps.length} sequential</span> },
    {
      key: "is_active",
      header: "Status",
      render: (r) => (
        <StatusBadge variant={r.is_active ? "success" : "neutral"}>
          {r.is_active ? "Active" : "Paused"}
        </StatusBadge>
      ),
    },
    {
      key: "actions",
      header: "Controls",
      align: "right",
      render: (r) => (
        <Button
          size="sm"
          variant="outline"
          leftIcon={r.is_active ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
          onClick={(e) => {
            e.stopPropagation();
            void handleToggle(r);
          }}
        >
          {r.is_active ? "Pause" : "Resume"}
        </Button>
      ),
    },
  ];

  const execColumns: TableColumn<AutomationExecutionDto>[] = [
    { key: "workflow_name", header: "Workflow", render: (r) => <span className="font-semibold">{r.workflow_name}</span> },
    { key: "account_name", header: "Account", render: (r) => <span className="text-xs text-[#EA580C]">{r.account_name ?? "—"}</span> },
    {
      key: "status",
      header: "Status",
      render: (r) => (
        <StatusBadge
          variant={
            r.status === "completed" ? "success" : r.status === "failed" ? "error" : "brand"
          }
        >
          {r.status}
        </StatusBadge>
      ),
    },
    {
      key: "actions",
      header: "Retry",
      align: "right",
      render: (r) =>
        r.status === "failed" && !isDemo ? (
          <Button
            size="sm"
            variant="outline"
            leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
            onClick={async (e) => {
              e.stopPropagation();
              await gtmflowApi.retryAutomationExecution(r.id, { token, organizationId });
              pushToast({ variant: "info", title: "Execution retried" });
              await loadAutomations();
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
        title="Automations"
        description="Sequential Celery workflows with bounded retries, loop prevention, and human-gated CRM sync."
        actions={
          <Button leftIcon={<Plus className="h-4 w-4" />} onClick={() => setCreateOpen(true)}>
            Create Workflow
          </Button>
        }
      />

      <Tabs
        items={[
          { id: "workflows", label: "Workflow List", badge: workflows.length },
          { id: "executions", label: "Execution History", badge: executions.length },
        ]}
        activeId={tab}
        onChange={setTab}
      />

      {loading ? (
        <SkeletonTable rows={4} />
      ) : error ? (
        <ErrorState title="Failed to load automations" message={error} onRetry={loadAutomations} />
      ) : tab === "workflows" ? (
        <DataTable
          columns={wfColumns}
          data={workflows}
          rowKey={(r) => r.id}
          onRowClick={setSelectedWorkflow}
          emptyState={
            <EmptyState
              icon={<Workflow className="h-6 w-6" />}
              title="No workflows configured"
              description="Create a sequential workflow to automate normalization, enrichment, and ICP scoring."
              action={<Button onClick={() => setCreateOpen(true)}>Create Workflow</Button>}
            />
          }
        />
      ) : (
        <DataTable
          columns={execColumns}
          data={executions}
          rowKey={(r) => r.id}
          onRowClick={setSelectedExecution}
          emptyState={
            <EmptyState
              icon={<Workflow className="h-6 w-6" />}
              title="No executions yet"
              description="Workflow executions will appear here with step-level logs."
            />
          }
        />
      )}

      <Drawer
        open={Boolean(selectedWorkflow)}
        onClose={() => setSelectedWorkflow(null)}
        title={selectedWorkflow?.name ?? ""}
        subtitle={selectedWorkflow?.trigger_type}
      >
        {selectedWorkflow && (
          <div className="space-y-4 text-sm">
            <StatusBadge variant={selectedWorkflow.is_active ? "success" : "neutral"}>
              {selectedWorkflow.is_active ? "Active" : "Paused"}
            </StatusBadge>
            <div>
              <h4 className="font-heading text-xs font-bold uppercase text-[#78716C]">
                Sequential Steps
              </h4>
              <ol className="mt-2 space-y-2">
                {selectedWorkflow.steps.map((s) => (
                  <li
                    key={s.id}
                    className="rounded-lg border border-[#E7E5E4] bg-[#FFF7ED]/50 px-3 py-2 text-xs font-medium"
                  >
                    {s.step_order}. {s.step_type}
                  </li>
                ))}
              </ol>
            </div>
          </div>
        )}
      </Drawer>

      <Drawer
        open={Boolean(selectedExecution)}
        onClose={() => setSelectedExecution(null)}
        title={selectedExecution?.workflow_name ?? ""}
        subtitle={selectedExecution?.status}
      >
        {selectedExecution && (
          <div className="space-y-4 text-xs">
            {selectedExecution.error_message && (
              <div className="rounded-lg border border-[#FCA5A5] bg-[#FEF2F2] p-3 text-[#DC2626]">
                {selectedExecution.error_message}
              </div>
            )}
            <div className="space-y-2">
              {selectedExecution.step_results.map((sr) => (
                <div
                  key={sr.step_order}
                  className="rounded-lg border border-[#E7E5E4] p-3 space-y-1"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold">
                      Step {sr.step_order}: {sr.step_type}
                    </span>
                    <StatusBadge variant={sr.status === "completed" ? "success" : "error"}>
                      {sr.status}
                    </StatusBadge>
                  </div>
                  <p className="text-[#78716C]">{sr.detail}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </Drawer>

      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Sequential Workflow Builder"
        description="Configure Trigger, optional Condition, and ordered Action steps."
        size="lg"
        footer={
          <>
            <Button variant="outline" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button disabled={!newName.trim()} onClick={() => void handleCreateWorkflow()}>
              Save Workflow
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <Input
            label="Workflow Name"
            placeholder="e.g. Import -> Normalize -> Score -> Approval"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
          />

          <div className="rounded-xl border border-[#E7E5E4] bg-[#FFF7ED]/40 p-3.5 space-y-2">
            <p className="text-xs font-bold uppercase text-[#EA580C]">1. Trigger</p>
            <Dropdown value={newTrigger} onChange={setNewTrigger} options={TRIGGER_OPTIONS} />
          </div>

          <div className="rounded-xl border border-[#E7E5E4] p-3.5 space-y-2">
            <p className="text-xs font-bold uppercase text-[#78716C]">2. Condition (Optional)</p>
            <div className="grid grid-cols-2 gap-3">
              <Dropdown
                value={condField}
                onChange={setCondField}
                options={[
                  { value: "hq_country", label: "HQ Country equals" },
                  { value: "industry", label: "Industry equals" },
                ]}
              />
              <Input
                placeholder="e.g. United States"
                value={condValue}
                onChange={(e) => setCondValue(e.target.value)}
              />
            </div>
          </div>

          <div className="rounded-xl border border-[#E7E5E4] p-3.5 space-y-2.5">
            <div className="flex items-center justify-between">
              <p className="text-xs font-bold uppercase text-[#1C1917]">3. Sequential Actions</p>
              <Button
                size="sm"
                variant="outline"
                onClick={() => setStepTypes((prev) => [...prev, "create_approval_request"])}
              >
                + Add Step
              </Button>
            </div>
            {stepTypes.map((st, idx) => (
              <div key={idx} className="flex items-center gap-2">
                <span className="w-6 text-xs font-semibold text-[#78716C]">{idx + 1}.</span>
                <div className="flex-1">
                  <Dropdown
                    value={st}
                    onChange={(val) =>
                      setStepTypes((prev) => prev.map((item, i) => (i === idx ? val : item)))
                    }
                    options={ACTION_OPTIONS}
                  />
                </div>
                {stepTypes.length > 1 && (
                  <button
                    type="button"
                    onClick={() => setStepTypes((prev) => prev.filter((_, i) => i !== idx))}
                    aria-label="Remove step"
                    className="rounded-lg p-1.5 text-[#78716C] hover:text-[#DC2626]"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      </Modal>
    </div>
  );
}
