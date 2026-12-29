import { Link } from "react-router-dom";
import { ArrowRight, CheckCircle2, Eye, ShieldCheck } from "lucide-react";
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
} from "@/components/ui";
import type { DemoAccount } from "@/data/demo/demoWorkspace";

export interface PendingApprovalsPanelProps {
  accounts: DemoAccount[];
  onInspect: (account: DemoAccount) => void;
}

export function PendingApprovalsPanel({ accounts, onInspect }: PendingApprovalsPanelProps) {
  const pending = accounts.filter((a) => a.approvalStatus === "pending_review");

  return (
    <Card className="flex flex-col justify-between">
      <div>
        <CardHeader>
          <div>
            <CardTitle>Pending Approvals</CardTitle>
            <CardDescription>Recently researched accounts awaiting human review</CardDescription>
          </div>
          <StatusBadge variant="warning">{pending.length} waiting</StatusBadge>
        </CardHeader>

        <CardContent className="space-y-3">
          {pending.length === 0 ? (
            <EmptyState
              icon={<CheckCircle2 className="h-5 w-5" />}
              title="Approval queue clear"
              description="All researched accounts have been reviewed by a human operator."
            />
          ) : (
            pending.map((acc) => (
              <div
                key={acc.id}
                className="flex flex-col gap-3 rounded-xl border border-[#E7E5E4] bg-[#FFF7ED]/40 p-3.5 transition-colors hover:border-[#FDBA74] sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="text-sm font-semibold text-[#1C1917]">{acc.name}</p>
                    <StatusBadge variant="brand" dot={false}>
                      ICP {acc.icpScore} · Tier {acc.icpTier}
                    </StatusBadge>
                  </div>
                  <p className="truncate text-xs text-[#78716C]">
                    Signal: <span className="font-medium text-[#1C1917]">{acc.topSignal}</span>
                  </p>
                </div>

                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => onInspect(acc)}
                  leftIcon={<Eye className="h-3.5 w-3.5" />}
                >
                  Review
                </Button>
              </div>
            ))
          )}
        </CardContent>
      </div>

      <CardFooter>
        <span className="flex items-center gap-1.5 text-xs text-[#78716C]">
          <ShieldCheck className="h-3.5 w-3.5 text-[#F97316]" />
          Human approval required before HubSpot sync
        </span>
        <Link to="/approvals">
          <Button size="sm" variant="ghost" rightIcon={<ArrowRight className="h-3.5 w-3.5" />}>
            Open Queue
          </Button>
        </Link>
      </CardFooter>
    </Card>
  );
}
