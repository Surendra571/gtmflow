import { useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ArrowRight, CheckCircle2, Play, RefreshCw, Workflow } from "lucide-react";
import {
  Button,
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
  EmptyState,
  StatusBadge,
  Tabs,
  useToast,
} from "@/components/ui";
import {
  AUTOMATION_EXECUTIONS,
  AUTOMATION_WORKFLOWS,
  type AutomationExecution,
  type AutomationWorkflow,
} from "@/data/demo/dashboardDemoData";

export interface AutomationPanelProps {
  workflows?: AutomationWorkflow[];
  executions?: AutomationExecution[];
  isDemo?: boolean;
}

export function AutomationPanel({
  workflows,
  executions,
  isDemo = true,
}: AutomationPanelProps) {
  const { pushToast } = useToast();
  const [tab, setTab] = useState("workflows");

  const activeWorkflows = isDemo ? AUTOMATION_WORKFLOWS : (workflows ?? []);
  const activeExecutions = isDemo ? AUTOMATION_EXECUTIONS : (executions ?? []);
  const failedExecutions = activeExecutions.filter((e) => e.status === "failed");

  return (
    <Card className="flex flex-col justify-between">
      <div>
        <CardHeader>
          <div>
            <CardTitle>Automation Health</CardTitle>
            <CardDescription>Active workflows, recent runs, and failed executions</CardDescription>
          </div>
          <StatusBadge variant={failedExecutions.length > 0 ? "warning" : "success"}>
            {failedExecutions.length} failed
          </StatusBadge>
        </CardHeader>

        <div className="px-5">
          <Tabs
            items={[
              { id: "workflows", label: "Active Workflows", badge: activeWorkflows.length },
              { id: "recent", label: "Recent Runs", badge: activeExecutions.length },
              { id: "failed", label: "Failed", badge: failedExecutions.length },
            ]}
            activeId={tab}
            onChange={setTab}
          />
        </div>

        <CardContent className="pt-4 space-y-3">
          {tab === "workflows" &&
            activeWorkflows.map((wf) => (
              <div
                key={wf.id}
                className="flex items-center justify-between gap-3 rounded-xl border border-[#E7E5E4] p-3"
              >
                <div className="flex items-start gap-2.5 min-w-0">
                  <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#FFEDD5] text-[#F97316]">
                    <Workflow className="h-4 w-4" />
                  </div>
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-[#1C1917]">{wf.name}</p>
                    <p className="truncate text-xs text-[#78716C]">{wf.trigger}</p>
                  </div>
                </div>
                <div className="text-right shrink-0">
                  <StatusBadge variant="success">Active</StatusBadge>
                  <p className="mt-1 text-[11px] text-[#78716C]">
                    {wf.runs24h} runs · {wf.successRate}
                  </p>
                </div>
              </div>
            ))}

          {tab === "recent" &&
            activeExecutions.map((exec) => (
              <div
                key={exec.id}
                className="flex items-center justify-between gap-3 rounded-xl border border-[#E7E5E4] p-3"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-[#1C1917]">
                    {exec.workflowName}
                  </p>
                  <p className="text-xs text-[#78716C]">
                    {exec.accountName} · {exec.duration} · {exec.timestamp}
                  </p>
                </div>
                <StatusBadge variant={exec.status === "succeeded" ? "success" : "error"}>
                  {exec.status === "succeeded" ? "Succeeded" : "Failed"}
                </StatusBadge>
              </div>
            ))}

          {tab === "failed" &&
            (failedExecutions.length === 0 ? (
              <EmptyState
                icon={<CheckCircle2 className="h-5 w-5" />}
                title="No failed executions"
                description="All recent Celery workflow runs completed cleanly."
              />
            ) : (
              failedExecutions.map((exec) => (
                <div
                  key={exec.id}
                  className="rounded-xl border border-[#FCA5A5] bg-[#FEF2F2]/60 p-3.5 space-y-2"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <AlertTriangle className="h-4 w-4 shrink-0 text-[#DC2626]" />
                      <p className="text-sm font-semibold text-[#1C1917]">
                        {exec.workflowName} — {exec.accountName}
                      </p>
                    </div>
                    <span className="text-xs text-[#78716C]">{exec.timestamp}</span>
                  </div>
                  <p className="text-xs text-[#78716C]">{exec.errorDetail}</p>
                  <div className="flex justify-end">
                    <Button
                      size="sm"
                      variant="outline"
                      leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
                      onClick={() =>
                        pushToast({
                          variant: "info",
                          title: "Retry blocked in Demo Mode",
                          description: "Sign in to re-queue failed Celery tasks.",
                        })
                      }
                    >
                      Retry Job
                    </Button>
                  </div>
                </div>
              ))
            ))}
        </CardContent>
      </div>

      <CardFooter>
        <span className="flex items-center gap-1.5 text-xs text-[#78716C]">
          <Play className="h-3.5 w-3.5 text-[#16A34A]" />4 Celery queues operational
        </span>
        <Link to="/automations">
          <Button size="sm" variant="ghost" rightIcon={<ArrowRight className="h-3.5 w-3.5" />}>
            Manage Workflows
          </Button>
        </Link>
      </CardFooter>
    </Card>
  );
}
