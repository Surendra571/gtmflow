import { Card, CardContent, CardDescription, CardHeader, CardTitle, StatusBadge } from "@/components/ui";
import {
  ACCOUNT_ACQUISITION_DATA,
  BUYING_SIGNALS_DATA,
  CRM_SYNC_OVERVIEW,
  ICP_DISTRIBUTION_DATA,
  LEAD_QUALIFICATION_TREND,
  type DateRangeKey,
} from "@/data/demo/dashboardDemoData";

export function LeadQualificationChart({ dateRange }: { dateRange: DateRangeKey }) {
  const points = LEAD_QUALIFICATION_TREND[dateRange];
  const maxVal = Math.max(...points.map((p) => p.imported), 1);

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Lead Qualification Trend</CardTitle>
          <CardDescription>Imported vs. deterministic ICP-qualified accounts</CardDescription>
        </div>
        <StatusBadge variant="brand" dot={false}>
          {dateRange.toUpperCase()}
        </StatusBadge>
      </CardHeader>
      <CardContent>
        <div className="flex h-48 items-end justify-between gap-3 pt-4">
          {points.map((pt) => {
            const importedH = Math.round((pt.imported / maxVal) * 100);
            const qualifiedH = Math.round((pt.qualified / maxVal) * 100);
            return (
              <div key={pt.label} className="flex flex-1 flex-col items-center gap-2 h-full justify-end">
                <div className="flex w-full max-w-[44px] items-end justify-center gap-1 h-36">
                  <div
                    title={`Imported: ${pt.imported}`}
                    style={{ height: `${importedH}%` }}
                    className="w-1/2 rounded-t-md bg-[#FFEDD5] transition-all duration-300"
                  />
                  <div
                    title={`Qualified: ${pt.qualified}`}
                    style={{ height: `${qualifiedH}%` }}
                    className="w-1/2 rounded-t-md bg-[#F97316] transition-all duration-300"
                  />
                </div>
                <span className="text-xs font-medium text-[#78716C]">{pt.label}</span>
              </div>
            );
          })}
        </div>
        <div className="mt-4 flex items-center gap-4 border-t border-[#E7E5E4] pt-3 text-xs text-[#78716C]">
          <span className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-[#FFEDD5]" /> Imported
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-[#F97316]" /> Qualified
          </span>
        </div>
      </CardContent>
    </Card>
  );
}

export function AccountAcquisitionChart() {
  const maxVal = Math.max(...ACCOUNT_ACQUISITION_DATA.map((d) => d.imported), 1);

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Account Acquisition by Source</CardTitle>
          <CardDescription>Funnel progression from import to qualification</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {ACCOUNT_ACQUISITION_DATA.map((row) => {
          const impW = Math.round((row.imported / maxVal) * 100);
          const qualW = Math.round((row.qualified / maxVal) * 100);
          return (
            <div key={row.channel} className="space-y-1.5">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-[#1C1917]">{row.channel}</span>
                <span className="text-[#78716C]">
                  {row.qualified} qualified / {row.imported} total
                </span>
              </div>
              <div className="h-2.5 w-full overflow-hidden rounded-full bg-[#FFF7ED] border border-[#E7E5E4]/60">
                <div
                  style={{ width: `${impW}%` }}
                  className="h-full rounded-full bg-[#FFEDD5] relative"
                >
                  <div
                    style={{ width: `${Math.round((qualW / Math.max(impW, 1)) * 100)}%` }}
                    className="h-full rounded-full bg-[#F97316]"
                  />
                </div>
              </div>
            </div>
          );
        })}
      </CardContent>
    </Card>
  );
}

export function IcpDistributionChart() {
  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>ICP Score Distribution</CardTitle>
          <CardDescription>Calculated by deterministic Python rules</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="space-y-3.5">
        {ICP_DISTRIBUTION_DATA.map((item) => (
          <div key={item.tier} className="space-y-1">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-[#1C1917]">{item.tier}</span>
              <span className="font-semibold text-[#1C1917]">
                {item.count} <span className="font-normal text-[#78716C]">({item.percentage}%)</span>
              </span>
            </div>
            <div className="h-2.5 w-full overflow-hidden rounded-full bg-[#F5F5F4]">
              <div
                style={{ width: `${item.percentage}%`, backgroundColor: item.color }}
                className="h-full rounded-full transition-all duration-300"
              />
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

export function BuyingSignalsChart() {
  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Buying Signals Distribution</CardTitle>
          <CardDescription>Pydantic-validated signals from xAI Grok</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        {BUYING_SIGNALS_DATA.map((sig) => (
          <div key={sig.type} className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 min-w-0">
              <span
                className="h-2.5 w-2.5 shrink-0 rounded-full"
                style={{ backgroundColor: sig.color }}
              />
              <span className="truncate text-xs font-medium text-[#1C1917]">{sig.type}</span>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <div className="h-2 w-24 overflow-hidden rounded-full bg-[#F5F5F4]">
                <div
                  style={{ width: `${sig.share}%`, backgroundColor: sig.color }}
                  className="h-full rounded-full"
                />
              </div>
              <span className="w-8 text-right text-xs font-semibold text-[#1C1917]">{sig.count}</span>
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

export function CrmSyncOverviewChart() {
  const { synced, pendingApproval, failed, totalEligible } = CRM_SYNC_OVERVIEW;
  const syncedPct = Math.round((synced / totalEligible) * 100);
  const pendingPct = Math.round((pendingApproval / totalEligible) * 100);
  const failedPct = Math.max(1, 100 - syncedPct - pendingPct);

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>CRM Synchronization Overview</CardTitle>
          <CardDescription>HubSpot sync gated by human approval</CardDescription>
        </div>
        <StatusBadge variant="success">{syncedPct}% Synced</StatusBadge>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex h-3.5 w-full overflow-hidden rounded-full bg-[#F5F5F4]">
          <div style={{ width: `${syncedPct}%` }} className="bg-[#16A34A]" title={`Synced: ${synced}`} />
          <div
            style={{ width: `${pendingPct}%` }}
            className="bg-[#D97706]"
            title={`Pending Approval: ${pendingApproval}`}
          />
          <div style={{ width: `${failedPct}%` }} className="bg-[#DC2626]" title={`Failed: ${failed}`} />
        </div>

        <div className="grid grid-cols-3 gap-3 pt-1">
          <div className="rounded-lg border border-[#E7E5E4] bg-[#FAFAF9] p-3">
            <p className="text-[11px] font-medium text-[#78716C]">Synced</p>
            <p className="mt-0.5 font-heading text-lg font-bold text-[#16A34A]">{synced}</p>
          </div>
          <div className="rounded-lg border border-[#E7E5E4] bg-[#FAFAF9] p-3">
            <p className="text-[11px] font-medium text-[#78716C]">Pending Gate</p>
            <p className="mt-0.5 font-heading text-lg font-bold text-[#D97706]">
              {pendingApproval}
            </p>
          </div>
          <div className="rounded-lg border border-[#E7E5E4] bg-[#FAFAF9] p-3">
            <p className="text-[11px] font-medium text-[#78716C]">Failed</p>
            <p className="mt-0.5 font-heading text-lg font-bold text-[#DC2626]">{failed}</p>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
