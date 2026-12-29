import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Copy, Eye, RefreshCw, XCircle } from "lucide-react";
import {
  Button,
  DataTable,
  Drawer,
  EmptyState,
  ErrorState,
  SkeletonTable,
  StatusBadge,
  useToast,
  type TableColumn,
} from "@/components/ui";
import { useAuthSession } from "@/app/AuthSessionContext";
import { ApiClientError } from "@/services/apiClient";
import {
  gtmflowApi,
  type DuplicateMatchDetailDto,
  type DuplicateMatchDto,
  type MergeHistoryDto,
} from "@/services/gtmflowApi";

const DEMO_MATCHES: DuplicateMatchDto[] = [
  {
    id: "demo-match-1",
    match_type: "fuzzy_name",
    confidence: 0.89,
    status: "pending",
    is_safe_exact: false,
    source_account_id: "acc-1",
    source_account_name: "Northstar Logistics AI",
    source_domain: "northstarlogistics.example",
    matched_account_id: "acc-1b",
    matched_account_name: "Northstar Logistix LLC",
    matched_domain: null,
    created_at: "Today",
    resolved_at: null,
  },
];

export function DeduplicationReviewPanel() {
  const { pushToast } = useToast();
  const { token, organizationId, isDemo } = useAuthSession();

  const [matches, setMatches] = useState<DuplicateMatchDto[]>([]);
  const [history, setHistory] = useState<MergeHistoryDto[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [detail, setDetail] = useState<DuplicateMatchDetailDto | null>(null);

  const loadData = useCallback(async () => {
    if (isDemo) {
      setMatches(DEMO_MATCHES);
      setHistory([]);
      setError(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [m, h] = await Promise.all([
        gtmflowApi.listDuplicateMatches("pending", { token, organizationId }),
        gtmflowApi.listMergeHistory({ token, organizationId }),
      ]);
      setMatches(m);
      setHistory(h);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load duplicate matches.");
    } finally {
      setLoading(false);
    }
  }, [isDemo, token, organizationId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleScan() {
    if (isDemo) {
      pushToast({
        variant: "info",
        title: "Demo Mode — Read Only",
        description: "Duplicate scanning runs on live workspaces.",
      });
      return;
    }
    try {
      const created = await gtmflowApi.scanDuplicates(0.82, { token, organizationId });
      pushToast({
        variant: "success",
        title: `Scan complete: ${created.length} new candidate(s)`,
      });
      await loadData();
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Scan failed",
        description: err instanceof ApiClientError ? err.message : "Unable to scan",
      });
    }
  }

  async function handleInspect(m: DuplicateMatchDto) {
    if (isDemo) {
      setDetail({
        ...m,
        merge_preview: {
          primary_account: {
            id: m.source_account_id,
            name: m.source_account_name,
            domain: m.source_domain,
            contact_count: 2,
          },
          secondary_account: {
            id: m.matched_account_id,
            name: m.matched_account_name,
            domain: m.matched_domain,
            contact_count: 1,
          },
          fields: [
            {
              field: "name",
              primary_value: m.source_account_name,
              secondary_value: m.matched_account_name,
              resulting_value: m.source_account_name,
            },
            {
              field: "domain",
              primary_value: m.source_domain,
              secondary_value: m.matched_domain,
              resulting_value: m.source_domain,
            },
          ],
          contacts_to_relink: 1,
        },
      });
      return;
    }
    try {
      const d = await gtmflowApi.getDuplicateMatchDetail(m.id, { token, organizationId });
      setDetail(d);
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Failed to load merge preview",
        description: err instanceof ApiClientError ? err.message : "Request failed",
      });
    }
  }

  async function handleApprove(matchId: string) {
    if (isDemo) {
      pushToast({
        variant: "info",
        title: "Demo Mode — Read Only",
        description: "Approving merges requires an authenticated workspace.",
      });
      return;
    }
    try {
      await gtmflowApi.approveDuplicateMerge(matchId, undefined, { token, organizationId });
      setDetail(null);
      pushToast({ variant: "success", title: "Accounts merged & history recorded" });
      await loadData();
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Merge failed",
        description: err instanceof ApiClientError ? err.message : "Request failed",
      });
    }
  }

  async function handleReject(matchId: string) {
    if (isDemo) {
      pushToast({
        variant: "info",
        title: "Demo Mode — Read Only",
        description: "Dismissing matches requires an authenticated workspace.",
      });
      return;
    }
    try {
      await gtmflowApi.rejectDuplicateMatch(matchId, { token, organizationId });
      setDetail(null);
      pushToast({ variant: "info", title: "Duplicate match dismissed" });
      await loadData();
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Dismiss failed",
        description: err instanceof ApiClientError ? err.message : "Request failed",
      });
    }
  }

  const columns: TableColumn<DuplicateMatchDto>[] = [
    {
      key: "pair",
      header: "Candidate Pair",
      render: (r) => (
        <div className="text-xs">
          <p className="font-semibold text-[#1C1917]">
            {r.source_account_name} ↔ {r.matched_account_name}
          </p>
          <p className="text-[#78716C]">
            {r.source_domain ?? "no domain"} · {r.matched_domain ?? "no domain"}
          </p>
        </div>
      ),
    },
    {
      key: "match_type",
      header: "Match Type",
      render: (r) => (
        <StatusBadge variant={r.is_safe_exact ? "success" : "warning"}>
          {r.match_type} ({Math.round(r.confidence * 100)}%)
        </StatusBadge>
      ),
    },
    {
      key: "actions",
      header: "Review",
      align: "right",
      render: (r) => (
        <Button
          size="sm"
          variant="outline"
          leftIcon={<Eye className="h-3.5 w-3.5" />}
          onClick={() => void handleInspect(r)}
        >
          Merge Preview
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="font-heading text-lg font-bold text-[#1C1917]">
            Duplicate Candidates ({matches.length})
          </h2>
          <p className="text-xs text-[#78716C]">
            Uncertain fuzzy matches are flagged for manual review and never silently merged.
          </p>
        </div>
        <Button
          variant="outline"
          leftIcon={<RefreshCw className="h-4 w-4" />}
          onClick={() => void handleScan()}
        >
          Scan Duplicates
        </Button>
      </div>

      {loading ? (
        <SkeletonTable rows={3} />
      ) : error ? (
        <ErrorState title="Deduplication error" message={error} onRetry={loadData} />
      ) : (
        <DataTable
          columns={columns}
          data={matches}
          rowKey={(r) => r.id}
          emptyState={
            <EmptyState
              icon={<Copy className="h-6 w-6" />}
              title="No pending duplicates"
              description="Run a duplicate scan to detect exact domain, email, or fuzzy name matches."
            />
          }
        />
      )}

      {history.length > 0 && (
        <div className="space-y-2">
          <h3 className="font-heading text-sm font-bold text-[#1C1917]">
            Merge History ({history.length})
          </h3>
          <div className="space-y-2">
            {history.map((h) => (
              <div
                key={h.id}
                className="flex items-center justify-between rounded-xl border border-[#E7E5E4] bg-white px-4 py-3 text-xs"
              >
                <span>
                  Primary <code className="font-mono">{h.primary_account_id}</code> merged{" "}
                  <code className="font-mono">{h.merged_account_id}</code>
                </span>
                <span className="text-[#78716C]">{h.created_at}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      <Drawer
        open={Boolean(detail)}
        onClose={() => setDetail(null)}
        title="Merge Preview"
        subtitle={
          detail
            ? `${detail.match_type} (${Math.round(detail.confidence * 100)}% confidence)`
            : undefined
        }
        footer={
          detail && (
            <>
              <Button
                variant="outline"
                leftIcon={<XCircle className="h-4 w-4" />}
                onClick={() => void handleReject(detail.id)}
              >
                Reject Match
              </Button>
              <Button
                leftIcon={<CheckCircle2 className="h-4 w-4" />}
                onClick={() => void handleApprove(detail.id)}
              >
                Approve Merge
              </Button>
            </>
          )
        }
      >
        {detail && (
          <div className="space-y-4">
            <p className="text-xs text-[#78716C]">
              Contacts to re-link: <strong>{detail.merge_preview.contacts_to_relink}</strong>
            </p>
            <div className="overflow-hidden rounded-xl border border-[#E7E5E4]">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#FFF7ED]/70 text-[#78716C]">
                  <tr>
                    <th className="px-3 py-2">Field</th>
                    <th className="px-3 py-2">Primary</th>
                    <th className="px-3 py-2">Secondary</th>
                    <th className="px-3 py-2">Result</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E7E5E4]">
                  {detail.merge_preview.fields.map((f) => (
                    <tr key={f.field}>
                      <td className="px-3 py-2 font-medium">{f.field}</td>
                      <td className="px-3 py-2">{f.primary_value ?? "—"}</td>
                      <td className="px-3 py-2">{f.secondary_value ?? "—"}</td>
                      <td className="px-3 py-2 font-semibold text-[#EA580C]">
                        {f.resulting_value ?? "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Drawer>
    </div>
  );
}
