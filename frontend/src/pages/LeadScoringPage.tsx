import { useCallback, useEffect, useState } from "react";
import { Gauge, Plus, RefreshCw } from "lucide-react";
import {
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Dropdown,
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
import { DEMO_ICP_RULES } from "@/data/demo/pagesDemoData";
import { IcpDistributionChart } from "@/features/dashboard/components/AnalyticsCharts";
import { ApiClientError } from "@/services/apiClient";
import {
  gtmflowApi,
  type IcpProfileDto,
  type ScoreExplanationDto,
  type ScoringRuleDto,
} from "@/services/gtmflowApi";

export function LeadScoringPage() {
  const { pushToast } = useToast();
  const { token, organizationId, isDemo } = useAuthSession();

  const [profiles, setProfiles] = useState<IcpProfileDto[]>([]);
  const [selectedProfileId, setSelectedProfileId] = useState("");
  const [rules, setRules] = useState<ScoringRuleDto[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [selectedAccountId, setSelectedAccountId] = useState(DEMO_ACCOUNTS[0].id);
  const [explanation, setExplanation] = useState<ScoreExplanationDto | null>(null);

  const [createOpen, setCreateOpen] = useState(false);
  const [newProfileName, setNewProfileName] = useState("");

  const loadProfiles = useCallback(async () => {
    if (isDemo) {
      const demoProfile: IcpProfileDto = {
        id: "demo-profile-1",
        organization_id: "demo-org",
        name: "Core Mid-Market SaaS",
        description: "Deterministic Python ICP ruleset",
        is_active: true,
        rules: DEMO_ICP_RULES.map((r) => ({
          id: r.id,
          icp_profile_id: "demo-profile-1",
          name: r.name,
          rule_type: r.criterion,
          config_json: {},
          weight: r.weight,
          is_enabled: r.enabled,
        })),
      };
      setProfiles([demoProfile]);
      setSelectedProfileId(demoProfile.id);
      setRules(demoProfile.rules);
      setError(null);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const list = await gtmflowApi.listIcpProfiles({ token, organizationId });
      setProfiles(list);
      if (list.length > 0) {
        const active = list.find((p) => p.id === selectedProfileId) ?? list[0];
        setSelectedProfileId(active.id);
        setRules(active.rules);
      } else {
        setRules([]);
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load ICP profiles.");
    } finally {
      setLoading(false);
    }
  }, [isDemo, token, organizationId, selectedProfileId]);

  useEffect(() => {
    void loadProfiles();
  }, [loadProfiles]);

  useEffect(() => {
    if (isDemo) {
      const acc = DEMO_ACCOUNTS.find((a) => a.id === selectedAccountId) ?? DEMO_ACCOUNTS[0];
      const qualifies = acc.icpScore >= 60;
      const category =
        acc.icpScore >= 80
          ? "High Priority"
          : acc.icpScore >= 60
            ? "Qualified"
            : acc.icpScore >= 40
              ? "Needs Review"
              : "Low Fit";
      setExplanation({
        account_id: acc.id,
        account_name: acc.name,
        latest_score: {
          id: `score-${acc.id}`,
          account_id: acc.id,
          icp_profile_id: "demo-profile-1",
          score: acc.icpScore,
          tier: acc.icpTier,
          category,
          qualifies,
          raw_points: acc.icpScore,
          max_possible_points: 100,
          calculated_at: "Today",
          contributions: acc.icpBreakdown.map((b, i) => ({
            rule_id: `r-${i}`,
            rule_name: b.rule,
            rule_type: "deterministic",
            enabled: true,
            matched: b.matched,
            weight: b.points,
            points_awarded: b.matched ? b.points : 0,
            reason: b.matched ? "Matched deterministic criterion" : "Criterion not met",
          })),
        },
        history: [
          {
            id: `hist-${acc.id}-1`,
            account_id: acc.id,
            icp_profile_id: "demo-profile-1",
            score: acc.icpScore,
            tier: acc.icpTier,
            category,
            qualifies,
            raw_points: acc.icpScore,
            max_possible_points: 100,
            calculated_at: "Today, 12:15 PM",
            contributions: [],
          },
        ],
      });
      return;
    }

    if (!selectedAccountId || selectedAccountId.startsWith("acc-")) return;
    gtmflowApi
      .getAccountScoreExplanation(selectedAccountId, { token, organizationId })
      .then(setExplanation)
      .catch(() => setExplanation(null));
  }, [isDemo, selectedAccountId, token, organizationId]);

  const totalPositiveWeight = rules.reduce(
    (acc, r) => (r.is_enabled && r.weight > 0 ? acc + r.weight : acc),
    0
  );

  async function handleToggleRule(rule: ScoringRuleDto) {
    if (isDemo) {
      setRules((prev) =>
        prev.map((r) => (r.id === rule.id ? { ...r, is_enabled: !r.is_enabled } : r))
      );
      return;
    }
    try {
      const updated = await gtmflowApi.updateScoringRule(
        rule.id,
        { is_enabled: !rule.is_enabled },
        { token, organizationId }
      );
      setRules((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Update failed",
        description: err instanceof ApiClientError ? err.message : "Unable to update rule",
      });
    }
  }

  async function handleWeightChange(rule: ScoringRuleDto, weight: number) {
    if (isDemo) {
      setRules((prev) => prev.map((r) => (r.id === rule.id ? { ...r, weight } : r)));
      return;
    }
    try {
      const updated = await gtmflowApi.updateScoringRule(
        rule.id,
        { weight },
        { token, organizationId }
      );
      setRules((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Update failed",
        description: err instanceof ApiClientError ? err.message : "Unable to update weight",
      });
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Lead Scoring (Deterministic ICP)"
        description="Lead scores are calculated deterministically by Python rules—never generated by an LLM."
        badge={
          <StatusBadge variant={totalPositiveWeight > 0 ? "success" : "warning"}>
            Positive Weight Pool: {totalPositiveWeight} pts
          </StatusBadge>
        }
        actions={
          <div className="flex flex-wrap items-center gap-2.5">
            {profiles.length > 0 && (
              <div className="w-52">
                <Dropdown
                  value={selectedProfileId}
                  onChange={(id) => {
                    setSelectedProfileId(id);
                    const p = profiles.find((pr) => pr.id === id);
                    if (p) setRules(p.rules);
                  }}
                  options={profiles.map((p) => ({ value: p.id, label: p.name }))}
                />
              </div>
            )}
            <Button
              variant="outline"
              leftIcon={<Plus className="h-4 w-4" />}
              onClick={() => setCreateOpen(true)}
            >
              New Profile
            </Button>
            <Button
              leftIcon={<RefreshCw className="h-4 w-4" />}
              onClick={async () => {
                if (isDemo || !selectedProfileId) {
                  pushToast({
                    variant: "info",
                    title: "Demo Mode — Read Only",
                    description: "Recalculating live organization scores requires a real workspace.",
                  });
                  return;
                }
                const res = await gtmflowApi.recalculateProfileScores(selectedProfileId, {
                  token,
                  organizationId,
                });
                pushToast({
                  variant: "success",
                  title: `Recalculated ${res.recalculated_count} account(s)`,
                });
              }}
            >
              Recalculate Scores
            </Button>
          </div>
        }
      />

      {loading ? (
        <SkeletonTable rows={5} />
      ) : error ? (
        <ErrorState title="Failed to load ICP scoring" message={error} onRetry={loadProfiles} />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="lg:col-span-7">
            <CardHeader>
              <div>
                <CardTitle>ICP Rules &amp; Weight Configuration</CardTitle>
                <CardDescription>
                  Enable/disable rules and configure positive or negative weights (0–100 normalized).
                </CardDescription>
              </div>
              <Gauge className="h-5 w-5 text-[#F97316]" />
            </CardHeader>
            <CardContent className="space-y-3">
              {rules.map((rule) => (
                <div
                  key={rule.id}
                  className="flex flex-col gap-3 rounded-xl border border-[#E7E5E4] p-4 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={rule.is_enabled}
                        onChange={() => void handleToggleRule(rule)}
                        className="h-4 w-4 accent-[#F97316]"
                      />
                      <span className="text-sm font-semibold text-[#1C1917]">{rule.name}</span>
                    </div>
                    <p className="text-xs text-[#78716C]">{rule.rule_type}</p>
                  </div>
                  <div className="w-28 shrink-0">
                    <Input
                      type="number"
                      min={-100}
                      max={100}
                      value={rule.weight}
                      onChange={(e) => void handleWeightChange(rule, Number(e.target.value) || 0)}
                      aria-label={`${rule.name} weight`}
                    />
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>

          <div className="lg:col-span-5 space-y-6">
            <IcpDistributionChart />

            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Score Explanation &amp; History</CardTitle>
                  <CardDescription>
                    Why an account qualifies (≥ 60) or fails, with individual rule contributions
                  </CardDescription>
                </div>
              </CardHeader>
              <CardContent className="space-y-4">
                {isDemo && (
                  <div className="flex flex-wrap gap-1.5">
                    {DEMO_ACCOUNTS.slice(0, 4).map((acc) => (
                      <Button
                        key={acc.id}
                        size="sm"
                        variant={acc.id === selectedAccountId ? "primary" : "outline"}
                        onClick={() => setSelectedAccountId(acc.id)}
                      >
                        {acc.name.split(" ")[0]}
                      </Button>
                    ))}
                  </div>
                )}

                {explanation?.latest_score && (
                  <div className="rounded-xl border border-[#E7E5E4] bg-[#FFF7ED]/50 p-4 space-y-3">
                    <div className="flex items-center justify-between">
                      <div>
                        <p className="font-semibold text-sm text-[#1C1917]">
                          {explanation.account_name}
                        </p>
                        <p className="text-xs text-[#78716C]">
                          {explanation.latest_score.qualifies ? "Qualifies for GTM outreach" : "Does not qualify yet"}
                        </p>
                      </div>
                      <StatusBadge variant={explanation.latest_score.qualifies ? "success" : "warning"}>
                        {explanation.latest_score.score}/100 · {explanation.latest_score.category}
                      </StatusBadge>
                    </div>

                    <div className="space-y-1.5">
                      {explanation.latest_score.contributions.map((c) => (
                        <div key={c.rule_id} className="flex items-center justify-between text-xs">
                          <span className="text-[#78716C]">{c.rule_name}</span>
                          <StatusBadge
                            variant={
                              c.points_awarded > 0
                                ? "success"
                                : c.points_awarded < 0
                                  ? "error"
                                  : "neutral"
                            }
                            dot={false}
                          >
                            {c.points_awarded > 0 ? `+${c.points_awarded}` : c.points_awarded} pts
                          </StatusBadge>
                        </div>
                      ))}
                    </div>

                    <div className="border-t border-[#E7E5E4] pt-2">
                      <p className="text-[11px] font-semibold text-[#1C1917]">
                        Score History ({explanation.history.length})
                      </p>
                      {explanation.history.slice(0, 3).map((h) => (
                        <p key={h.id} className="text-[11px] text-[#78716C]">
                          {h.calculated_at}: {h.score}/100 ({h.category})
                        </p>
                      ))}
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      )}

      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Create ICP Profile"
        description="Seeds the 8 default deterministic scoring rules."
        footer={
          <>
            <Button variant="outline" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button
              disabled={!newProfileName.trim()}
              onClick={async () => {
                if (isDemo) {
                  pushToast({
                    variant: "info",
                    title: "Demo Mode — Read Only",
                    description: "Creating ICP profiles requires an authenticated workspace.",
                  });
                  setCreateOpen(false);
                  return;
                }
                await gtmflowApi.createIcpProfile(
                  { name: newProfileName, seed_defaults: true },
                  { token, organizationId }
                );
                setCreateOpen(false);
                setNewProfileName("");
                await loadProfiles();
              }}
            >
              Create Profile
            </Button>
          </>
        }
      >
        <Input
          label="Profile Name"
          placeholder="e.g. Enterprise Security EMEA"
          value={newProfileName}
          onChange={(e) => setNewProfileName(e.target.value)}
        />
      </Modal>
    </div>
  );
}
