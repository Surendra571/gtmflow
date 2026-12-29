import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, ExternalLink, MessageSquareWarning, ShieldCheck, XCircle } from "lucide-react";
import {
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Dropdown,
  EmptyState,
  ErrorState,
  Input,
  Modal,
  PageHeader,
  SkeletonTable,
  StatusBadge,
  useToast,
} from "@/components/ui";
import { useAuthSession } from "@/app/AuthSessionContext";
import { DEMO_ACCOUNTS } from "@/data/demo/demoWorkspace";
import { DEMO_APPROVAL_HISTORY } from "@/data/demo/pagesDemoData";
import { ApiClientError } from "@/services/apiClient";
import {
  gtmflowApi,
  type ApprovalDetailDto,
  type ApprovalSummaryDto,
} from "@/services/gtmflowApi";

export function ApprovalsPage() {
  const { pushToast } = useToast();
  const { token, organizationId, isDemo } = useAuthSession();

  const [statusFilter, setStatusFilter] = useState("pending");
  const [typeFilter, setTypeFilter] = useState("all");
  const [items, setItems] = useState<ApprovalSummaryDto[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [detail, setDetail] = useState<ApprovalDetailDto | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [confirmAction, setConfirmAction] = useState<
    "approved" | "rejected" | "changes_requested" | null
  >(null);
  const [decisionNotes, setDecisionNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const loadInbox = useCallback(async () => {
    if (isDemo) {
      const demoItems: ApprovalSummaryDto[] = DEMO_ACCOUNTS.filter(
        (a) => statusFilter === "all" || (statusFilter === "pending" ? a.approvalStatus === "pending_review" : a.approvalStatus === statusFilter)
      ).map((a) => ({
        id: `demo-apr-${a.id}`,
        organization_id: "demo-org",
        account_id: a.id,
        account_name: a.name,
        account_domain: a.domain,
        icp_score: a.icpScore,
        icp_tier: a.icpTier,
        approval_type: "ai_research_review",
        status: a.approvalStatus === "pending_review" ? "pending" : a.approvalStatus,
        assigned_reviewer_id: null,
        assigned_reviewer_name: "Alex Kim",
        summary: a.executiveSummary,
        crm_sync_eligible: a.approvalStatus === "approved",
        created_at: "Today",
        updated_at: "Today",
      }));
      setItems(demoItems);
      setSelectedId((prev) => prev || demoItems[0]?.id || "");
      setError(null);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const resp = await gtmflowApi.listApprovals(
        {
          status: statusFilter !== "all" ? statusFilter : undefined,
          approval_type: typeFilter !== "all" ? typeFilter : undefined,
          page: 1,
          page_size: 25,
        },
        { token, organizationId }
      );
      setItems(resp.items);
      if (resp.items.length > 0 && !resp.items.some((i) => i.id === selectedId)) {
        setSelectedId(resp.items[0].id);
      } else if (resp.items.length === 0) {
        setSelectedId("");
        setDetail(null);
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load approval inbox.");
    } finally {
      setLoading(false);
    }
  }, [isDemo, statusFilter, typeFilter, token, organizationId, selectedId]);

  useEffect(() => {
    void loadInbox();
  }, [loadInbox]);

  useEffect(() => {
    if (!selectedId) return;
    if (isDemo) {
      const item = items.find((i) => i.id === selectedId) ?? items[0];
      const acc = DEMO_ACCOUNTS.find((a) => a.id === item?.account_id);
      if (!item || !acc) {
        setDetail(null);
        return;
      }
      setDetail({
        ...item,
        ai_research: {
          id: "demo-res",
          model_name: "claude-3-7-sonnet-latest (Demo)",
          overview: acc.executiveSummary,
          business_model: "B2B SaaS",
          pain_points: ["Manual prospect enrichment", "CRM hygiene"],
          outreach_angle: "Human-gated HubSpot automation",
        },
        sources: [
          {
            title: "Company Careers",
            url: `https://${acc.domain}/careers`,
            snippet: acc.topSignal,
            source_type: "web",
          },
        ],
        buying_signals: [
          {
            signal_type: "hiring",
            title: acc.topSignal,
            confidence: acc.signalConfidence,
            evidence_snippet: acc.topSignal,
            source_url: `https://${acc.domain}/careers`,
          },
        ],
        icp_explanation: {
          category: acc.icpScore >= 80 ? "High Priority" : "Qualified",
          contributions: acc.icpBreakdown.map((b) => ({
            rule_name: b.rule,
            points_awarded: b.matched ? b.points : 0,
            reason: b.matched ? "Matched" : "Unmatched",
          })),
        },
        proposed_changes: {
          crm_action: "upsert_company_and_contacts",
          fields: { name: acc.name, domain: acc.domain, icp_score: acc.icpScore },
        },
        approved_snapshot_hash: null,
        history: DEMO_APPROVAL_HISTORY.map((h) => ({
          id: h.id,
          actor_user_id: "demo-u",
          actor_name: h.decidedBy,
          action: h.decision,
          notes: h.notes,
          created_at: h.timestamp,
        })),
      });
      return;
    }

    gtmflowApi
      .getApprovalDetail(selectedId, { token, organizationId })
      .then(setDetail)
      .catch(() => setDetail(null));
  }, [selectedId, isDemo, items, token, organizationId]);

  async function handleConfirmDecision() {
    if (!confirmAction || !detail) return;
    if (isDemo) {
      pushToast({
        variant: "info",
        title: "Demo Mode — Read Only",
        description: "Approval decisions require an authenticated Clerk workspace.",
      });
      setConfirmAction(null);
      setDecisionNotes("");
      return;
    }
    setSubmitting(true);
    try {
      await gtmflowApi.submitApprovalDecision(
        detail.id,
        { action: confirmAction, notes: decisionNotes || undefined },
        { token, organizationId }
      );
      setConfirmAction(null);
      setDecisionNotes("");
      pushToast({ variant: "success", title: `Approval marked '${confirmAction}'` });
      await loadInbox();
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Decision failed",
        description: err instanceof ApiClientError ? err.message : "Request failed",
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Approvals"
        description="Human-in-the-loop review gate. AI research and proposed CRM changes require explicit human approval."
        badge={<StatusBadge variant="warning">{items.length} in view</StatusBadge>}
      />

      <div className="flex flex-wrap gap-3">
        <div className="w-48">
          <Dropdown
            value={statusFilter}
            onChange={setStatusFilter}
            options={[
              { value: "pending", label: "Pending" },
              { value: "approved", label: "Approved" },
              { value: "changes_requested", label: "Changes Requested" },
              { value: "rejected", label: "Rejected" },
              { value: "all", label: "All Statuses" },
            ]}
          />
        </div>
        <div className="w-56">
          <Dropdown
            value={typeFilter}
            onChange={setTypeFilter}
            options={[
              { value: "all", label: "All Approval Types" },
              { value: "ai_research_review", label: "AI Research Review" },
              { value: "account_qualification_review", label: "Account Qualification" },
              { value: "contact_update_review", label: "Contact Update" },
              { value: "crm_sync_approval", label: "CRM Sync Approval" },
            ]}
          />
        </div>
      </div>

      {loading ? (
        <SkeletonTable rows={5} />
      ) : error ? (
        <ErrorState title="Failed to load approvals" message={error} onRetry={loadInbox} />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<CheckCircle2 className="h-6 w-6" />}
          title="Approval Inbox Clear"
          description="No approval requests match the selected status or type filters."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="lg:col-span-4 space-y-2.5">
            {items.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setSelectedId(item.id)}
                className={`w-full rounded-xl border p-4 text-left transition-colors ${
                  selectedId === item.id
                    ? "border-[#F97316] bg-[#FFF7ED]"
                    : "border-[#E7E5E4] bg-white hover:bg-[#FAFAF9]"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-sm text-[#1C1917]">{item.account_name}</span>
                  {item.icp_score !== null && (
                    <StatusBadge variant="brand" dot={false}>
                      ICP {item.icp_score}
                    </StatusBadge>
                  )}
                </div>
                <div className="mt-1.5 flex items-center justify-between text-xs text-[#78716C]">
                  <span>{item.approval_type}</span>
                  <span>{item.status}</span>
                </div>
              </button>
            ))}
          </div>

          <Card className="lg:col-span-8">
            {detail ? (
              <>
                <CardHeader>
                  <div>
                    <CardTitle>{detail.account_name}</CardTitle>
                    <CardDescription>
                      {detail.account_domain ?? "no domain"} · Reviewer:{" "}
                      {detail.assigned_reviewer_name ?? "Unassigned (Any Authorized Member)"}
                    </CardDescription>
                  </div>
                  {detail.crm_sync_eligible && (
                    <StatusBadge variant="success">
                      <ShieldCheck className="h-3.5 w-3.5 mr-1" />
                      CRM Sync Eligible
                    </StatusBadge>
                  )}
                </CardHeader>
                <CardContent className="space-y-5">
                  {detail.ai_research && (
                    <div>
                      <h4 className="font-heading text-sm font-bold text-[#1C1917]">
                        AI Research ({detail.ai_research.model_name})
                      </h4>
                      <p className="mt-1 text-sm text-[#78716C]">{detail.ai_research.overview}</p>
                    </div>
                  )}

                  {detail.sources.length > 0 && (
                    <div>
                      <h4 className="font-heading text-sm font-bold text-[#1C1917]">
                        Evidence &amp; Sources
                      </h4>
                      <div className="mt-2 space-y-2">
                        {detail.sources.map((src) => (
                          <div
                            key={src.url}
                            className="flex items-center justify-between rounded-lg border border-[#E7E5E4] px-3 py-2 text-xs"
                          >
                            <span className="truncate text-[#78716C]">{src.snippet ?? src.title}</span>
                            <a
                              href={src.url}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 font-medium text-[#2563EB] hover:underline shrink-0"
                            >
                              <span>Source</span>
                              <ExternalLink className="h-3 w-3" />
                            </a>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {detail.icp_explanation?.contributions && (
                    <div>
                      <h4 className="font-heading text-sm font-bold text-[#1C1917]">
                        ICP Score Explanation
                      </h4>
                      <div className="mt-2 grid gap-2 sm:grid-cols-2">
                        {detail.icp_explanation.contributions.map((c) => (
                          <div
                            key={c.rule_name}
                            className="flex items-center justify-between rounded-lg border border-[#E7E5E4] px-3 py-2 text-xs"
                          >
                            <span>{c.rule_name}</span>
                            <StatusBadge variant={c.points_awarded > 0 ? "success" : "neutral"} dot={false}>
                              {c.points_awarded > 0 ? `+${c.points_awarded}` : c.points_awarded}
                            </StatusBadge>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {detail.proposed_changes && (
                    <div>
                      <h4 className="font-heading text-sm font-bold text-[#1C1917]">
                        Proposed CRM Changes
                      </h4>
                      <pre className="mt-1.5 overflow-x-auto rounded-lg bg-[#FAFAF9] p-3 font-mono text-xs text-[#1C1917]">
                        {JSON.stringify(detail.proposed_changes, null, 2)}
                      </pre>
                    </div>
                  )}

                  <div className="flex flex-wrap items-center gap-2.5 border-t border-[#E7E5E4] pt-4">
                    <Button
                      leftIcon={<CheckCircle2 className="h-4 w-4" />}
                      disabled={detail.status === "approved"}
                      onClick={() => setConfirmAction("approved")}
                    >
                      Approve for CRM Sync
                    </Button>
                    <Button
                      variant="outline"
                      leftIcon={<MessageSquareWarning className="h-4 w-4" />}
                      disabled={detail.status === "approved" || detail.status === "rejected"}
                      onClick={() => setConfirmAction("changes_requested")}
                    >
                      Request Changes
                    </Button>
                    <Button
                      variant="danger"
                      leftIcon={<XCircle className="h-4 w-4" />}
                      disabled={detail.status === "approved" || detail.status === "rejected"}
                      onClick={() => setConfirmAction("rejected")}
                    >
                      Reject
                    </Button>
                  </div>

                  {detail.history.length > 0 && (
                    <div className="border-t border-[#E7E5E4] pt-3 space-y-1.5">
                      <h4 className="font-heading text-xs font-bold uppercase tracking-wider text-[#78716C]">
                        Immutable Review History
                      </h4>
                      {detail.history.map((h) => (
                        <p key={h.id} className="text-xs text-[#78716C]">
                          <strong className="text-[#1C1917]">{h.actor_name}</strong> marked{" "}
                          <span className="font-semibold">{h.action}</span> ({h.created_at})
                          {h.notes ? ` — "${h.notes}"` : ""}
                        </p>
                      ))}
                    </div>
                  )}
                </CardContent>
              </>
            ) : (
              <CardContent className="py-12 text-center text-sm text-[#78716C]">
                Select an approval request to inspect research and evidence.
              </CardContent>
            )}
          </Card>
        </div>
      )}

      <Modal
        open={Boolean(confirmAction)}
        onClose={() => {
          setConfirmAction(null);
          setDecisionNotes("");
        }}
        title={`Confirm "${confirmAction?.replace("_", " ") ?? ""}"`}
        description="This decision is recorded in the immutable approval audit trail."
        footer={
          <>
            <Button
              variant="outline"
              onClick={() => {
                setConfirmAction(null);
                setDecisionNotes("");
              }}
            >
              Cancel
            </Button>
            <Button
              loading={submitting}
              variant={confirmAction === "rejected" ? "danger" : "primary"}
              disabled={
                (confirmAction === "rejected" || confirmAction === "changes_requested") &&
                !decisionNotes.trim()
              }
              onClick={() => void handleConfirmDecision()}
            >
              Confirm Decision
            </Button>
          </>
        }
      >
        <Input
          label={
            confirmAction === "rejected" || confirmAction === "changes_requested"
              ? "Reason (Required)"
              : "Notes (Optional)"
          }
          placeholder="Enter review notes..."
          value={decisionNotes}
          onChange={(e) => setDecisionNotes(e.target.value)}
        />
      </Modal>
    </div>
  );
}
