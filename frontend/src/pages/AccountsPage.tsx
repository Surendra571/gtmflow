import { useCallback, useEffect, useMemo, useState } from "react";
import { Building2, ExternalLink, Plus, Sparkles, Trash2 } from "lucide-react";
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
  Pagination,
  SearchField,
  SkeletonTable,
  StatusBadge,
  Tabs,
  useToast,
  type TableColumn,
} from "@/components/ui";
import { DeduplicationReviewPanel } from "@/features/accounts/components/DeduplicationReviewPanel";
import { useAuthSession } from "@/app/AuthSessionContext";
import { DEMO_ACCOUNTS } from "@/data/demo/demoWorkspace";
import { ApiClientError } from "@/services/apiClient";
import { gtmflowApi, type AccountDto } from "@/services/gtmflowApi";

interface AccountRow {
  id: string;
  name: string;
  domain: string;
  industry: string;
  employeeRange: string;
  country: string;
  icpScore: number | null;
  icpTier: string | null;
  qualificationStatus: string;
  enrichmentStatus: string;
  approvalStatus: "pending_review" | "approved" | "rejected";
  lastEnriched: string;
  summary?: string;
}

function mapDtoToRow(dto: AccountDto): AccountRow {
  return {
    id: dto.id,
    name: dto.name,
    domain: dto.normalized_domain ?? dto.domain ?? "—",
    industry: dto.industry ?? "—",
    employeeRange: dto.employee_range ?? "—",
    country: dto.hq_country ?? "—",
    icpScore: dto.icp_score,
    icpTier: dto.icp_tier,
    qualificationStatus: dto.qualification_status,
    enrichmentStatus: dto.enrichment_status,
    approvalStatus: dto.approval_status,
    lastEnriched: dto.last_enriched_at
      ? new Date(dto.last_enriched_at).toLocaleDateString()
      : "Pending",
    summary: dto.description ?? undefined,
  };
}

export function AccountsPage() {
  const { pushToast } = useToast();
  const { token, organizationId, isDemo } = useAuthSession();

  const [search, setSearch] = useState("");
  const [activeTab, setActiveTab] = useState("directory");
  const [tierFilter, setTierFilter] = useState("all");
  const [qualFilter, setQualFilter] = useState("all");
  const [page, setPage] = useState(1);

  const [rows, setRows] = useState<AccountRow[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [selected, setSelected] = useState<AccountRow | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [newName, setNewName] = useState("");
  const [newDomain, setNewDomain] = useState("");
  const [newIndustry, setNewIndustry] = useState("");
  const [newCountry, setNewCountry] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const pageSize = 10;

  const loadAccounts = useCallback(async () => {
    if (isDemo) {
      // Public Demo Mode uses isolated fictional demo data only
      const mapped: AccountRow[] = DEMO_ACCOUNTS.map((a) => ({
        id: a.id,
        name: a.name,
        domain: a.domain,
        industry: a.industry,
        employeeRange: a.employees <= 250 ? "50-250" : "251-500",
        country: a.country,
        icpScore: a.icpScore,
        icpTier: a.icpTier,
        qualificationStatus: a.approvalStatus === "approved" ? "qualified" : "pending",
        enrichmentStatus: "completed",
        approvalStatus: a.approvalStatus,
        lastEnriched: "Demo Snapshot",
        summary: a.executiveSummary,
      }));
      const filtered = mapped.filter((r) => {
        const q = search.toLowerCase();
        const mSearch =
          r.name.toLowerCase().includes(q) ||
          r.domain.toLowerCase().includes(q) ||
          r.industry.toLowerCase().includes(q);
        const mTier = tierFilter === "all" || r.icpTier === tierFilter;
        const mQual = qualFilter === "all" || r.qualificationStatus === qualFilter;
        return mSearch && mTier && mQual;
      });
      setRows(filtered);
      setTotal(filtered.length);
      setTotalPages(1);
      setError(null);
      return;
    }

    // Authenticated Workspace: real API only, zero demo data
    setLoading(true);
    setError(null);
    try {
      const resp = await gtmflowApi.listAccounts(
        {
          page,
          page_size: pageSize,
          search: search || undefined,
          min_icp_score: tierFilter === "A" ? 80 : undefined,
          qualification_status: qualFilter !== "all" ? qualFilter : undefined,
        },
        { token, organizationId }
      );
      setRows(resp.items.map(mapDtoToRow));
      setTotal(resp.total);
      setTotalPages(resp.total_pages);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load accounts.");
      setRows([]);
    } finally {
      setLoading(false);
    }
  }, [isDemo, token, organizationId, page, search, tierFilter, qualFilter]);

  useEffect(() => {
    void loadAccounts();
  }, [loadAccounts]);

  async function handleCreateAccount() {
    if (isDemo) {
      pushToast({
        variant: "info",
        title: "Demo Mode — Read Only",
        description: "Sign in with Clerk to create accounts in a real workspace.",
      });
      setCreateOpen(false);
      return;
    }
    setSubmitting(true);
    try {
      await gtmflowApi.createAccount(
        {
          name: newName,
          domain: newDomain || undefined,
          industry: newIndustry || undefined,
          hq_country: newCountry || undefined,
        },
        { token, organizationId }
      );
      setCreateOpen(false);
      setNewName("");
      setNewDomain("");
      setNewIndustry("");
      setNewCountry("");
      pushToast({ variant: "success", title: "Account created" });
      await loadAccounts();
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Unable to create account",
        description: err instanceof ApiClientError ? err.message : "Request failed",
      });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleArchiveAccount(acc: AccountRow) {
    if (isDemo) {
      pushToast({
        variant: "info",
        title: "Demo Mode — Read Only",
        description: "Archiving accounts is disabled in public demo mode.",
      });
      return;
    }
    try {
      await gtmflowApi.archiveAccount(acc.id, { token, organizationId });
      setSelected(null);
      pushToast({ variant: "success", title: `Archived ${acc.name}` });
      await loadAccounts();
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Archive failed",
        description: err instanceof ApiClientError ? err.message : "Request failed",
      });
    }
  }

  const columns: TableColumn<AccountRow>[] = useMemo(
    () => [
      {
        key: "name",
        header: "Company & Domain",
        render: (row) => (
          <div>
            <p className="font-semibold text-[#1C1917]">{row.name}</p>
            <p className="text-xs text-[#78716C]">{row.domain}</p>
          </div>
        ),
      },
      { key: "industry", header: "Industry", render: (row) => <span className="text-xs">{row.industry}</span> },
      { key: "employeeRange", header: "Employees", render: (row) => <span className="text-xs text-[#78716C]">{row.employeeRange}</span> },
      { key: "country", header: "Country", render: (row) => <span className="text-xs">{row.country}</span> },
      {
        key: "icpScore",
        header: "ICP Score",
        render: (row) =>
          row.icpScore !== null ? (
            <div className="flex items-center gap-1.5">
              <span className="font-heading font-bold">{row.icpScore}</span>
              {row.icpTier && (
                <StatusBadge variant={row.icpTier === "A" ? "brand" : "neutral"} dot={false}>
                  Tier {row.icpTier}
                </StatusBadge>
              )}
            </div>
          ) : (
            <span className="text-xs text-[#78716C]">Unscored</span>
          ),
      },
      {
        key: "qualificationStatus",
        header: "Qualification",
        render: (row) => (
          <StatusBadge variant={row.approvalStatus === "approved" ? "success" : "warning"}>
            {row.qualificationStatus}
          </StatusBadge>
        ),
      },
      { key: "lastEnriched", header: "Last Enriched", render: (row) => <span className="text-xs text-[#78716C]">{row.lastEnriched}</span> },
    ],
    []
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Accounts"
        description="Normalized, deduplicated B2B accounts scoped to your organization."
        badge={<StatusBadge variant="brand">{total} accounts</StatusBadge>}
        actions={
          <Button leftIcon={<Plus className="h-4 w-4" />} onClick={() => setCreateOpen(true)}>
            Add Account
          </Button>
        }
      />

      <Tabs
        items={[
          { id: "directory", label: "Accounts Directory", badge: total },
          { id: "dedup", label: "Duplicate Review & Merge" },
        ]}
        activeId={activeTab}
        onChange={setActiveTab}
      />

      {activeTab === "dedup" ? (
        <DeduplicationReviewPanel />
      ) : (
        <>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="w-full sm:w-80">
          <SearchField
            value={search}
            onValueChange={(v) => {
              setSearch(v);
              setPage(1);
            }}
            placeholder="Search company, domain, industry..."
          />
        </div>
        <div className="flex flex-wrap gap-2.5">
          <div className="w-40">
            <Dropdown
              value={tierFilter}
              onChange={(v) => {
                setTierFilter(v);
                setPage(1);
              }}
              options={[
                { value: "all", label: "All Tiers" },
                { value: "A", label: "Tier A (80+)" },
                { value: "B", label: "Tier B" },
                { value: "C", label: "Tier C" },
              ]}
            />
          </div>
          <div className="w-44">
            <Dropdown
              value={qualFilter}
              onChange={(v) => {
                setQualFilter(v);
                setPage(1);
              }}
              options={[
                { value: "all", label: "All Qualification" },
                { value: "qualified", label: "Qualified" },
                { value: "unqualified", label: "Unqualified" },
              ]}
            />
          </div>
        </div>
      </div>

      {loading ? (
        <SkeletonTable rows={5} />
      ) : error ? (
        <ErrorState title="Failed to load accounts" message={error} onRetry={loadAccounts} />
      ) : (
        <DataTable
          columns={columns}
          data={rows}
          rowKey={(r) => r.id}
          onRowClick={setSelected}
          emptyState={
            <EmptyState
              icon={<Building2 className="h-6 w-6" />}
              title="No accounts found"
              description={
                isDemo
                  ? "Clear filters to inspect fictional demo accounts."
                  : "Create or import accounts to start building your pipeline."
              }
              action={
                <Button variant="outline" onClick={() => setCreateOpen(true)}>
                  Add First Account
                </Button>
              }
            />
          }
        />
      )}

      <Pagination
        page={page}
        totalPages={totalPages}
        totalItems={total}
        pageSize={pageSize}
        onPageChange={setPage}
      />
        </>
      )}

      <Drawer
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        title={selected?.name ?? ""}
        subtitle={selected ? `${selected.domain} · ${selected.country}` : undefined}
        footer={
          selected && (
            <>
              <Button
                variant="outline"
                leftIcon={<Sparkles className="h-4 w-4" />}
                onClick={async () => {
                  if (isDemo) {
                    pushToast({
                      variant: "info",
                      title: "Demo Mode — Read Only",
                      description: "Enrichment jobs run in authenticated workspaces.",
                    });
                    return;
                  }
                  try {
                    await gtmflowApi.triggerAccountEnrichment(selected.id, {
                      token,
                      organizationId,
                    });
                    pushToast({
                      variant: "success",
                      title: `Enrichment queued for ${selected.name}`,
                    });
                    await loadAccounts();
                  } catch (err) {
                    pushToast({
                      variant: "error",
                      title: "Enrichment failed",
                      description:
                        err instanceof ApiClientError ? err.message : "Request failed",
                    });
                  }
                }}
              >
                Enrich Account
              </Button>
              <Button
                variant="danger"
                leftIcon={<Trash2 className="h-4 w-4" />}
                onClick={() => void handleArchiveAccount(selected)}
              >
                Archive
              </Button>
              <Button variant="outline" onClick={() => setSelected(null)}>
                Close
              </Button>
            </>
          )
        }
      >
        {selected && (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <StatusBadge variant="info">{selected.industry}</StatusBadge>
              <StatusBadge variant="neutral">{selected.employeeRange} employees</StatusBadge>
              <StatusBadge
                variant={
                  selected.enrichmentStatus === "completed"
                    ? "success"
                    : selected.enrichmentStatus === "failed"
                      ? "error"
                      : "warning"
                }
              >
                Enrichment: {selected.enrichmentStatus}
              </StatusBadge>
            </div>
            {selected.summary && <p className="text-sm text-[#78716C]">{selected.summary}</p>}
            <div className="flex items-center gap-1.5 text-xs text-[#EA580C]">
              <ExternalLink className="h-3.5 w-3.5" />
              <span>{selected.domain}</span>
            </div>
          </div>
        )}
      </Drawer>

      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Add Account"
        description="Domains and company names are normalized automatically."
        footer={
          <>
            <Button variant="outline" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button loading={submitting} disabled={!newName.trim()} onClick={() => void handleCreateAccount()}>
              Save Account
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <Input label="Company Name" value={newName} onChange={(e) => setNewName(e.target.value)} required />
          <Input label="Domain" placeholder="acme.com" value={newDomain} onChange={(e) => setNewDomain(e.target.value)} />
          <Input label="Industry" placeholder="B2B SaaS" value={newIndustry} onChange={(e) => setNewIndustry(e.target.value)} />
          <Input label="HQ Country" placeholder="United States" value={newCountry} onChange={(e) => setNewCountry(e.target.value)} />
        </div>
      </Modal>
    </div>
  );
}
