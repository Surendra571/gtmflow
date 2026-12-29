import { useState } from "react";
import {
  CheckCircle2,
  Copy,
  FileSpreadsheet,
  Gauge,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  UploadCloud,
  Wand2,
} from "lucide-react";
import {
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  StatusBadge,
  Tabs,
  useToast,
} from "@/components/ui";
import {
  AGENT_ACTIVITY_EVENTS,
  type AgentActivityEvent,
  type AgentEventType,
} from "@/data/demo/dashboardDemoData";

const eventIcons: Record<AgentEventType, typeof Sparkles> = {
  prospect_imported: FileSpreadsheet,
  company_normalized: Wand2,
  duplicate_detected: Copy,
  enrichment_completed: RefreshCw,
  icp_calculated: Gauge,
  ai_research_completed: Sparkles,
  approval_requested: ShieldAlert,
  crm_sync_completed: UploadCloud,
};

export interface AgentActivityPanelProps {
  events?: AgentActivityEvent[];
  isDemo?: boolean;
}

export function AgentActivityPanel({ events, isDemo = true }: AgentActivityPanelProps) {
  const { pushToast } = useToast();
  const [filter, setFilter] = useState("all");

  const sourceEvents = isDemo ? AGENT_ACTIVITY_EVENTS : (events ?? []);

  const filtered = sourceEvents.filter((evt) => {
    if (filter === "ai_crm") {
      return (
        evt.type === "ai_research_completed" ||
        evt.type === "approval_requested" ||
        evt.type === "crm_sync_completed"
      );
    }
    if (filter === "pipeline") {
      return (
        evt.type === "prospect_imported" ||
        evt.type === "company_normalized" ||
        evt.type === "duplicate_detected" ||
        evt.type === "enrichment_completed" ||
        evt.type === "icp_calculated"
      );
    }
    return true;
  });

  return (
    <Card className="flex flex-col">
      <CardHeader>
        <div>
          <CardTitle>AI Agent Activity</CardTitle>
          <CardDescription>Live-style pipeline &amp; human-gate event timeline</CardDescription>
        </div>
        <Button
          size="sm"
          variant="ghost"
          leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
          onClick={() =>
            pushToast({
              variant: "info",
              title: "Activity timeline synced",
              description: "Showing latest fictional demo pipeline events.",
            })
          }
        >
          Refresh
        </Button>
      </CardHeader>

      <div className="px-5">
        <Tabs
          items={[
            { id: "all", label: "All Events", badge: AGENT_ACTIVITY_EVENTS.length },
            { id: "pipeline", label: "Data & Scoring" },
            { id: "ai_crm", label: "AI & CRM Gate" },
          ]}
          activeId={filter}
          onChange={setFilter}
        />
      </div>

      <CardContent className="pt-4">
        {filtered.length === 0 ? (
          <EmptyState
            icon={<CheckCircle2 className="h-5 w-5" />}
            title="No matching activity"
            description="No events match the selected filter."
          />
        ) : (
          <ol className="relative space-y-4 border-l border-[#E7E5E4] pl-5 ml-2">
            {filtered.map((evt: AgentActivityEvent) => {
              const Icon = eventIcons[evt.type];
              return (
                <li key={evt.id} className="relative">
                  <span className="absolute -left-[29px] top-0.5 flex h-6 w-6 items-center justify-center rounded-full border border-[#E7E5E4] bg-white text-[#F97316] shadow-sm">
                    <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                  </span>
                  <div className="flex flex-col gap-1 sm:flex-row sm:items-start sm:justify-between">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-sm font-semibold text-[#1C1917]">{evt.title}</p>
                        <span className="text-xs font-medium text-[#EA580C]">
                          {evt.accountName}
                        </span>
                      </div>
                      <p className="mt-0.5 text-xs text-[#78716C]">{evt.description}</p>
                    </div>
                    <div className="flex items-center gap-2 shrink-0 sm:flex-col sm:items-end">
                      <StatusBadge variant={evt.status}>{evt.statusLabel}</StatusBadge>
                      <span className="text-[11px] text-[#78716C]">{evt.timestamp}</span>
                    </div>
                  </div>
                </li>
              );
            })}
          </ol>
        )}
      </CardContent>
    </Card>
  );
}
