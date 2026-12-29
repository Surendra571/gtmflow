import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ExternalLink,
  Link2,
  Plus,
  RefreshCw,
  Save,
  Trash2,
} from "lucide-react";
import {
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  DataTable,
  EmptyState,
  ErrorState,
  Input,
  PageHeader,
  SkeletonTable,
  StatusBadge,
  useToast,
  type TableColumn,
} from "@/components/ui";
import { useAuthSession } from "@/app/AuthSessionContext";
import { DEMO_HUBSPOT_MAPPINGS, DEMO_SYNC_HISTORY } from "@/data/demo/pagesDemoData";
import { ApiClientError } from "@/services/apiClient";
import {
  gtmflowApi,
  type CrmSyncLogDto,
  type HubSpotConnectionStatusDto,
  type HubSpotFieldMappingDto,
} from "@/services/gtmflowApi";

type MappingRow = HubSpotFieldMappingDto & { _id: string };

function withRowIds(rows: HubSpotFieldMappingDto[]): MappingRow[] {
  return rows.map((r, i) => ({ ...r, _id: `${r.source_field}-${i}` }));
}

export function CrmIntegrationsPage() {
  const { pushToast } = useToast();
  const { token, organizationId, isDemo } = useAuthSession();

  const [statusData, setStatusData] = useState<HubSpotConnectionStatusDto | null>(null);
  const [mappings, setMappings] = useState<MappingRow[]>([]);
  const [syncLogs, setSyncLogs] = useState<CrmSyncLogDto[]>([]);
  const [hsProperties, setHsProperties] = useState<{ name: string; label: string }[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [tokenInput, setTokenInput] = useState("");
  const [portalIdInput, setPortalIdInput] = useState("");
  const [savingToken, setSavingToken] = useState(false);
  const [savingMappings, setSavingMappings] = useState(false);
  const [loadingProps, setLoadingProps] = useState(false);

  const loadData = useCallback(async () => {
    if (isDemo) {
      setStatusData({
        connected: false,
        provider: "hubspot",
        auth_mode: null,
        portal_id: null,
        last_verified_at: null,
        health: "demo_preview",
      });
      setMappings(
        withRowIds(
          DEMO_HUBSPOT_MAPPINGS.map((m) => ({
            source_field: m.gtmflowField,
            target_property: m.hubspotProperty,
            direction: m.direction,
            is_required: m.required,
          }))
        )
      );
      setSyncLogs(
        DEMO_SYNC_HISTORY.map((s) => ({
          id: s.id,
          account_id: s.id,
          account_name: s.accountName,
          action: s.action,
          status: s.status,
          request_payload_json: null,
          response_payload_json: s.hubspotId ? { hubspot_id: s.hubspotId } : null,
          error_message: s.status === "failed" ? "Missing required domain field" : null,
          attempt_number: 1,
          created_at: s.timestamp,
        }))
      );
      return;
    }

    setLoading(true);
    setError(null);
    const ctx = { token, organizationId, isDemo };
    try {
      const [st, maps, logs] = await Promise.all([
        gtmflowApi.getHubSpotStatus(ctx),
        gtmflowApi.getHubSpotMappings(ctx),
        gtmflowApi.listCrmSyncLogs(ctx),
      ]);
      setStatusData(st);
      setMappings(withRowIds(maps));
      setSyncLogs(logs);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to load HubSpot integration status."
      );
    } finally {
      setLoading(false);
    }
  }, [isDemo, organizationId, token]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  // Handle OAuth callback query parameters (?code=...&state=...) when returning from HubSpot
  useEffect(() => {
    if (isDemo) return;
    const params = new URLSearchParams(window.location.search);
    const code = params.get("code");
    const state = params.get("state");
    if (!code || !state) return;

    const ctx = { token, organizationId, isDemo };
    void (async () => {
      try {
        const res = await gtmflowApi.completeHubSpotOAuthCallback({ code, state }, ctx);
        setStatusData(res);
        pushToast({
          variant: "success",
          title: "HubSpot Connected via OAuth",
          description: "OAuth credentials encrypted and verified.",
        });
        window.history.replaceState({}, "", window.location.pathname);
        void loadData();
      } catch (err) {
        pushToast({
          variant: "error",
          title: "HubSpot OAuth Failed",
          description: err instanceof ApiClientError ? err.message : "OAuth callback failed.",
        });
      }
    })();
  }, [isDemo, loadData, organizationId, pushToast, token]);

  async function handleConnectToken() {
    if (isDemo) {
      pushToast({
        variant: "info",
        title: "Demo Mode (Read-Only)",
        description: "Sign in to a workspace to connect a HubSpot sandbox or production portal.",
      });
      return;
    }
    if (!tokenInput.trim()) {
      pushToast({
        variant: "warning",
        title: "Token Required",
        description: "Enter a HubSpot Private App access token.",
      });
      return;
    }
    setSavingToken(true);
    try {
      const ctx = { token, organizationId, isDemo };
      const res = await gtmflowApi.connectHubSpotToken(
        {
          access_token: tokenInput.trim(),
          portal_id: portalIdInput.trim() || null,
        },
        ctx
      );
      setStatusData(res);
      setTokenInput("");
      pushToast({
        variant: "success",
        title: "HubSpot Verified & Connected",
        description: res.portal_id
          ? `Connected to portal ${res.portal_id}.`
          : "Credentials encrypted and verified.",
      });
      void loadData();
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Verification Failed",
        description: err instanceof ApiClientError ? err.message : "Could not verify token.",
      });
    } finally {
      setSavingToken(false);
    }
  }

  async function handleStartOAuth() {
    if (isDemo) {
      pushToast({
        variant: "info",
        title: "Demo Mode (Read-Only)",
        description: "Sign in to initiate HubSpot OAuth.",
      });
      return;
    }
    try {
      const ctx = { token, organizationId, isDemo };
      const { authorize_url } = await gtmflowApi.getHubSpotOAuthAuthorizeUrl(ctx);
      window.location.assign(authorize_url);
    } catch (err) {
      pushToast({
        variant: "error",
        title: "OAuth Unavailable",
        description:
          err instanceof ApiClientError
            ? err.message
            : "HubSpot OAuth client is not configured on the server.",
      });
    }
  }

  async function handleFetchProperties() {
    if (isDemo) return;
    setLoadingProps(true);
    try {
      const ctx = { token, organizationId, isDemo };
      const props = await gtmflowApi.listHubSpotProperties("companies", ctx);
      setHsProperties(props);
      pushToast({
        variant: "success",
        title: "HubSpot Properties Loaded",
        description: `Fetched ${props.length} company properties from HubSpot.`,
      });
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Failed to Fetch Properties",
        description: err instanceof ApiClientError ? err.message : "HubSpot API error.",
      });
    } finally {
      setLoadingProps(false);
    }
  }

  async function handleSaveMappings() {
    if (isDemo) return;
    setSavingMappings(true);
    try {
      const ctx = { token, organizationId, isDemo };
      const payload: HubSpotFieldMappingDto[] = mappings.map(
        ({ source_field, target_property, direction, is_required }) => ({
          source_field,
          target_property,
          direction,
          is_required,
        })
      );
      const saved = await gtmflowApi.saveHubSpotMappings(payload, ctx);
      setMappings(withRowIds(saved));
      pushToast({
        variant: "success",
        title: "Field Mappings Saved",
        description: `${saved.length} mapping rules updated.`,
      });
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Save Failed",
        description: err instanceof ApiClientError ? err.message : "Could not save mappings.",
      });
    } finally {
      setSavingMappings(false);
    }
  }

  function updateMappingRow(rowId: string, patch: Partial<HubSpotFieldMappingDto>) {
    setMappings((prev) => prev.map((row) => (row._id === rowId ? { ...row, ...patch } : row)));
  }

  function addMappingRow() {
    setMappings((prev) => [
      ...prev,
      {
        _id: `new-${Date.now()}-${prev.length}`,
        source_field: "industry",
        target_property: "industry",
        direction: "outbound",
        is_required: false,
      },
    ]);
  }

  function removeMappingRow(rowId: string) {
    setMappings((prev) => prev.filter((row) => row._id !== rowId));
  }

  const mappingCols: TableColumn<MappingRow>[] = [
    {
      key: "source_field",
      header: "GTMFlow Field",
      render: (r) =>
        isDemo ? (
          <code className="font-mono text-xs">{r.source_field}</code>
        ) : (
          <Input
            value={r.source_field}
            onChange={(e) => updateMappingRow(r._id, { source_field: e.target.value })}
            className="h-8 font-mono text-xs"
          />
        ),
    },
    {
      key: "target_property",
      header: "HubSpot Property",
      render: (r) =>
        isDemo ? (
          <code className="font-mono text-xs text-[#EA580C]">{r.target_property}</code>
        ) : (
          <Input
            value={r.target_property}
            onChange={(e) => updateMappingRow(r._id, { target_property: e.target.value })}
            list="hubspot-company-props"
            className="h-8 font-mono text-xs text-[#EA580C]"
          />
        ),
    },
    {
      key: "direction",
      header: "Direction",
      render: (r) => <span className="text-xs">{r.direction}</span>,
    },
    {
      key: "is_required",
      header: "Required",
      render: (r) =>
        isDemo ? (
          <StatusBadge variant={r.is_required ? "brand" : "neutral"} dot={false}>
            {r.is_required ? "Required" : "Optional"}
          </StatusBadge>
        ) : (
          <button
            type="button"
            onClick={() => updateMappingRow(r._id, { is_required: !r.is_required })}
            className="cursor-pointer"
          >
            <StatusBadge variant={r.is_required ? "brand" : "neutral"} dot={false}>
              {r.is_required ? "Required" : "Optional"}
            </StatusBadge>
          </button>
        ),
    },
    ...(!isDemo
      ? [
          {
            key: "actions",
            header: "",
            render: (r: MappingRow) => (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => removeMappingRow(r._id)}
                aria-label="Remove mapping"
              >
                <Trash2 className="h-4 w-4 text-[#78716C]" />
              </Button>
            ),
          } as TableColumn<MappingRow>,
        ]
      : []),
  ];

  const syncCols: TableColumn<CrmSyncLogDto>[] = [
    {
      key: "account_name",
      header: "Account",
      render: (r) => <span className="font-semibold">{r.account_name ?? r.account_id}</span>,
    },
    {
      key: "action",
      header: "Action",
      render: (r) => <code className="font-mono text-xs">{r.action}</code>,
    },
    {
      key: "status",
      header: "Status",
      render: (r) => (
        <StatusBadge
          variant={r.status === "success" || r.status === "synced" ? "success" : "error"}
        >
          {r.status}
        </StatusBadge>
      ),
    },
    {
      key: "attempt_number",
      header: "Attempt",
      render: (r) => <span className="text-xs text-[#78716C]">#{r.attempt_number}</span>,
    },
    {
      key: "error_message",
      header: "Details / Error",
      render: (r) =>
        r.error_message ? (
          <span className="flex items-center gap-1 text-xs text-[#DC2626]">
            <AlertCircle className="h-3.5 w-3.5 shrink-0" />
            {r.error_message}
          </span>
        ) : (
          <span className="flex items-center gap-1 text-xs text-[#16A34A]">
            <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
            Confirmed by HubSpot
          </span>
        ),
    },
    {
      key: "created_at",
      header: "Time",
      render: (r) => (
        <span className="text-xs text-[#78716C]">
          {isDemo ? r.created_at : new Date(r.created_at).toLocaleString()}
        </span>
      ),
    },
  ];

  const isConnected = statusData?.connected ?? false;

  return (
    <div className="space-y-6">
      <PageHeader
        title="CRM Integrations"
        description="Connect HubSpot with encrypted tenant credentials, configure field mappings, and monitor human-approved CRM syncs."
        badge={
          isDemo ? (
            <StatusBadge variant="warning">Demo Preview · Read-Only</StatusBadge>
          ) : isConnected ? (
            <StatusBadge variant="success">
              Connected · {statusData?.health ?? "healthy"}
            </StatusBadge>
          ) : (
            <StatusBadge variant="neutral">Not Connected</StatusBadge>
          )
        }
        actions={
          !isDemo ? (
            <Button
              variant="outline"
              size="sm"
              leftIcon={<RefreshCw className="h-4 w-4" />}
              onClick={() => void loadData()}
            >
              Refresh
            </Button>
          ) : undefined
        }
      />

      {error && <ErrorState message={error} onRetry={() => void loadData()} />}

      <Card>
        <CardHeader>
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#FFEDD5] text-[#F97316]">
              <Link2 className="h-5 w-5" />
            </div>
            <div>
              <CardTitle>HubSpot Connection</CardTitle>
              <CardDescription>
                Credentials are encrypted at rest with Fernet and never logged or returned. Only
                human-approved accounts can sync to HubSpot.
              </CardDescription>
            </div>
          </div>
          <StatusBadge variant={isConnected ? "success" : "neutral"}>
            {isConnected
              ? `Connected (${statusData?.auth_mode ?? "token"}${
                  statusData?.portal_id ? ` · Portal ${statusData.portal_id}` : ""
                })`
              : "Not Connected"}
          </StatusBadge>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="flex-1">
              <Input
                type="password"
                label="HubSpot Private App / Sandbox Token"
                placeholder="pat-na1-..."
                value={tokenInput}
                onChange={(e) => setTokenInput(e.target.value)}
                disabled={isDemo || savingToken}
              />
            </div>
            <div className="w-full sm:w-44">
              <Input
                label="Portal ID (optional)"
                placeholder="12345678"
                value={portalIdInput}
                onChange={(e) => setPortalIdInput(e.target.value)}
                disabled={isDemo || savingToken}
              />
            </div>
            <Button
              leftIcon={<RefreshCw className="h-4 w-4" />}
              loading={savingToken}
              onClick={() => void handleConnectToken()}
            >
              Verify &amp; Save
            </Button>
            <Button
              variant="outline"
              leftIcon={<ExternalLink className="h-4 w-4" />}
              onClick={() => void handleStartOAuth()}
            >
              Connect OAuth
            </Button>
          </div>
        </CardContent>
      </Card>

      {hsProperties.length > 0 && (
        <datalist id="hubspot-company-props">
          {hsProperties.map((p) => (
            <option key={p.name} value={p.name}>
              {p.label}
            </option>
          ))}
        </datalist>
      )}

      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-heading text-lg font-bold text-[#1C1917]">Field Mapping</h2>
          {!isDemo && (
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                loading={loadingProps}
                disabled={!isConnected}
                onClick={() => void handleFetchProperties()}
              >
                Fetch HubSpot Properties
              </Button>
              <Button
                variant="outline"
                size="sm"
                leftIcon={<Plus className="h-4 w-4" />}
                onClick={addMappingRow}
              >
                Add Mapping
              </Button>
              <Button
                size="sm"
                leftIcon={<Save className="h-4 w-4" />}
                loading={savingMappings}
                disabled={!isConnected}
                onClick={() => void handleSaveMappings()}
              >
                Save Mappings
              </Button>
            </div>
          )}
        </div>
        {loading ? (
          <SkeletonTable rows={4} />
        ) : mappings.length === 0 ? (
          <EmptyState
            icon={<Link2 className="h-6 w-6" />}
            title="No field mappings configured"
            description="Connect HubSpot to seed default company and contact field mappings."
          />
        ) : (
          <DataTable
            columns={mappingCols}
            data={mappings}
            rowKey={(r) => r._id}
          />
        )}
      </div>

      <div className="space-y-3">
        <h2 className="font-heading text-lg font-bold text-[#1C1917]">Sync History</h2>
        {loading ? (
          <SkeletonTable rows={4} />
        ) : syncLogs.length === 0 ? (
          <EmptyState
            icon={<RefreshCw className="h-6 w-6" />}
            title="No CRM syncs yet"
            description="Approve a researched account in the Approvals inbox before triggering a HubSpot sync."
          />
        ) : (
          <DataTable columns={syncCols} data={syncLogs} rowKey={(r) => r.id} />
        )}
      </div>
    </div>
  );
}
