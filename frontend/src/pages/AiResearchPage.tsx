import { useCallback, useEffect, useState } from "react";
import { ExternalLink, RefreshCw, Sparkles } from "lucide-react";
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
  PageHeader,
  SkeletonTable,
  StatusBadge,
  useToast,
} from "@/components/ui";
import { useAuthSession } from "@/app/AuthSessionContext";
import { DEMO_AI_RESEARCH } from "@/data/demo/pagesDemoData";
import { ApiClientError } from "@/services/apiClient";
import {
  gtmflowApi,
  type AccountDto,
  type ResearchDetailDto,
} from "@/services/gtmflowApi";

export function AiResearchPage() {
  const { pushToast } = useToast();
  const { token, organizationId, isDemo } = useAuthSession();

  const [accounts, setAccounts] = useState<AccountDto[]>([]);
  const [selectedAccountId, setSelectedAccountId] = useState(
    isDemo ? DEMO_AI_RESEARCH[0].accountId : ""
  );
  const [detail, setDetail] = useState<ResearchDetailDto | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAccountsAndResearch = useCallback(async () => {
    if (isDemo) {
      const demo =
        DEMO_AI_RESEARCH.find((r) => r.accountId === selectedAccountId) ?? DEMO_AI_RESEARCH[0];
      setDetail({
        id: `demo-res-${demo.accountId}`,
        account_id: demo.accountId,
        account_name: demo.accountName,
        model_name: `${demo.model} (Cached Demo)`,
        prompt_version: "v1.0",
        status: "completed",
        error_message: null,
        token_usage: { total_tokens: 412 },
        latency_ms: 820,
        created_at: "Cached Demo",
        structured_output: {
          company_overview: demo.overview,
          business_model: demo.businessModel,
          target_customers: "Mid-market B2B revenue & operations teams",
          likely_operational_challenges: ["Manual prospect qualification"],
          potential_pain_points: demo.painPoints,
          buying_signals: demo.buyingSignals.map((s) => ({
            signal_type: s.type.toLowerCase(),
            title: s.title,
            summary: s.evidence,
            confidence: s.confidence,
            evidence_snippet: s.evidence,
            source_url: s.sourceUrl,
            is_verified_fact: s.confidence === "high",
          })),
          icp_alignment_explanation: demo.icpFitExplanation,
          suggested_outreach_angle: demo.outreachAngle,
          relevant_decision_maker_roles: ["VP Revenue Operations", "CRO"],
          confidence_level: "high",
          sources: demo.buyingSignals.map((s) => ({
            title: s.title,
            url: s.sourceUrl,
            snippet: s.evidence,
            source_type: "web",
          })),
          research_limitations: ["Cached fictional demo research — not live Claude AI output."],
        },
      });
      setError(null);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const accResp = await gtmflowApi.listAccounts({ page: 1, page_size: 25 }, { token, organizationId });
      setAccounts(accResp.items);
      const activeId = selectedAccountId || accResp.items[0]?.id || "";
      if (activeId && activeId !== selectedAccountId) {
        setSelectedAccountId(activeId);
      }
      if (!activeId) {
        setDetail(null);
        return;
      }
      const hist = await gtmflowApi.listAccountResearchHistory(activeId, { token, organizationId });
      if (hist.length > 0) {
        const d = await gtmflowApi.getResearchDetail(hist[0].id, { token, organizationId });
        setDetail(d);
      } else {
        setDetail(null);
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load AI research.");
    } finally {
      setLoading(false);
    }
  }, [isDemo, selectedAccountId, token, organizationId]);

  useEffect(() => {
    void loadAccountsAndResearch();
  }, [loadAccountsAndResearch]);

  async function handleRunResearch() {
    if (isDemo) {
      pushToast({
        variant: "info",
        title: "Demo Mode — Cached Research",
        description: "Live Claude AI research runs only in authenticated workspaces with ANTHROPIC_API_KEY.",
      });
      return;
    }
    if (!selectedAccountId) return;
    try {
      await gtmflowApi.triggerCompanyResearch(selectedAccountId, { token, organizationId });
      pushToast({ variant: "success", title: "Claude AI research queued" });
      await loadAccountsAndResearch();
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Research trigger failed",
        description: err instanceof ApiClientError ? err.message : "Request failed",
      });
    }
  }

  const out = detail?.structured_output;

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Research (Claude)"
        description="Pydantic-validated company intelligence, verified facts vs. hypotheses, and buying signals."
        badge={
          detail ? (
            <StatusBadge variant="brand">
              {detail.model_name} · {detail.prompt_version}
            </StatusBadge>
          ) : undefined
        }
        actions={
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="w-56">
              <Dropdown
                value={selectedAccountId}
                onChange={setSelectedAccountId}
                options={
                  isDemo
                    ? DEMO_AI_RESEARCH.map((r) => ({
                        value: r.accountId,
                        label: r.accountName,
                        description: r.domain,
                      }))
                    : accounts.map((a) => ({
                        value: a.id,
                        label: a.name,
                        description: a.normalized_domain ?? undefined,
                      }))
                }
              />
            </div>
            <Button leftIcon={<Sparkles className="h-4 w-4" />} onClick={() => void handleRunResearch()}>
              Run Claude Research
            </Button>
          </div>
        }
      />

      {loading ? (
        <SkeletonTable rows={5} />
      ) : error ? (
        <ErrorState title="AI Research Error" message={error} onRetry={loadAccountsAndResearch} />
      ) : !detail || !out ? (
        <EmptyState
          icon={<Sparkles className="h-6 w-6" />}
          title="No AI research report yet"
          description="Select an account and run Claude AI research to generate structured intelligence."
          action={
            <Button onClick={() => void handleRunResearch()}>Start Research</Button>
          }
        />
      ) : detail.status === "failed" ? (
        <ErrorState
          title="Research validation failed"
          message={detail.error_message ?? "Model output was rejected."}
          onRetry={async () => {
            await gtmflowApi.retryResearch(detail.id, { token, organizationId });
            await loadAccountsAndResearch();
          }}
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="lg:col-span-7">
            <CardHeader>
              <div>
                <CardTitle>{detail.account_name} — Structured Intelligence</CardTitle>
                <CardDescription>
                  Confidence: {out.confidence_level} · Latency: {detail.latency_ms ?? 0}ms · Tokens:{" "}
                  {detail.token_usage?.total_tokens ?? 0}
                </CardDescription>
              </div>
              <StatusBadge variant="success">{out.confidence_level} confidence</StatusBadge>
            </CardHeader>
            <CardContent className="space-y-5">
              <div>
                <h4 className="font-heading text-sm font-bold text-[#1C1917]">Company Overview</h4>
                <p className="mt-1 text-sm text-[#78716C]">{out.company_overview}</p>
              </div>
              <div>
                <h4 className="font-heading text-sm font-bold text-[#1C1917]">Business Model</h4>
                <p className="mt-1 text-sm text-[#78716C]">{out.business_model}</p>
              </div>
              <div>
                <h4 className="font-heading text-sm font-bold text-[#1C1917]">Target Customers</h4>
                <p className="mt-1 text-sm text-[#78716C]">{out.target_customers}</p>
              </div>
              <div>
                <h4 className="font-heading text-sm font-bold text-[#1C1917]">
                  Operational Challenges &amp; Pain Points
                </h4>
                <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-[#78716C]">
                  {[...out.likely_operational_challenges, ...out.potential_pain_points].map((pt) => (
                    <li key={pt}>{pt}</li>
                  ))}
                </ul>
              </div>
              <div className="rounded-xl border border-[#FDBA74]/60 bg-[#FFF7ED] p-4">
                <h4 className="font-heading text-sm font-bold text-[#EA580C]">
                  Suggested Outreach Angle
                </h4>
                <p className="mt-1 text-sm text-[#1C1917]">{out.suggested_outreach_angle}</p>
                <p className="mt-2 text-xs text-[#78716C]">
                  Decision-makers: {out.relevant_decision_maker_roles.join(", ")}
                </p>
              </div>
            </CardContent>
          </Card>

          <div className="lg:col-span-5 space-y-6">
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Buying Signals &amp; Evidence</CardTitle>
                  <CardDescription>Verified facts distinguished from hypotheses</CardDescription>
                </div>
              </CardHeader>
              <CardContent className="space-y-3">
                {out.buying_signals.map((sig) => (
                  <div key={sig.title} className="rounded-xl border border-[#E7E5E4] p-3.5 space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <StatusBadge variant="brand" dot={false}>
                        {sig.signal_type}
                      </StatusBadge>
                      <StatusBadge variant={sig.is_verified_fact ? "success" : "warning"}>
                        {sig.is_verified_fact ? "Verified Fact" : "Hypothesis"} · {sig.confidence}
                      </StatusBadge>
                    </div>
                    <p className="text-sm font-semibold text-[#1C1917]">{sig.title}</p>
                    <p className="text-xs text-[#78716C]">{sig.evidence_snippet}</p>
                    {sig.source_url && (
                      <a
                        href={sig.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-xs font-medium text-[#2563EB] hover:underline"
                      >
                        <span>Source evidence</span>
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                  </div>
                ))}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>ICP Alignment &amp; Limitations</CardTitle>
                <RefreshCw className="h-4 w-4 text-[#78716C]" />
              </CardHeader>
              <CardContent className="space-y-3 text-sm text-[#78716C]">
                <p>{out.icp_alignment_explanation}</p>
                {out.research_limitations.length > 0 && (
                  <div className="border-t border-[#E7E5E4] pt-2.5 text-xs">
                    <p className="font-semibold text-[#1C1917]">Research Limitations</p>
                    <ul className="mt-1 list-disc pl-4 space-y-1">
                      {out.research_limitations.map((lim) => (
                        <li key={lim}>{lim}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
