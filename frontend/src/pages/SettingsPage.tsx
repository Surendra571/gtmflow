import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { LogOut, Plus, Trash2, UserPlus } from "lucide-react";
import {
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  DataTable,
  Dropdown,
  EmptyState,
  ErrorState,
  Input,
  PageHeader,
  SkeletonTable,
  StatusBadge,
  Tabs,
  useToast,
  type TableColumn,
} from "@/components/ui";
import { useAuthSession } from "@/app/AuthSessionContext";
import { DEMO_ICP_RULES, DEMO_TEAM_MEMBERS } from "@/data/demo/pagesDemoData";
import { ApiClientError } from "@/services/apiClient";
import {
  gtmflowApi,
  type IcpProfileDto,
  type OrganizationMemberDto,
} from "@/services/gtmflowApi";

export function SettingsPage() {
  const navigate = useNavigate();
  const { pushToast } = useToast();
  const {
    token,
    organizationId,
    isDemo,
    sessionExpired,
    signIn,
    setOrganizationId,
    signOut,
  } = useAuthSession();

  const [tab, setTab] = useState("workspace");
  const [orgName, setOrgName] = useState("GTMFlow Public Demo (Fictional)");
  const [newOrgName, setNewOrgName] = useState("");
  const [clerkTokenInput, setClerkTokenInput] = useState("");

  const [members, setMembers] = useState<OrganizationMemberDto[]>([]);
  const [profiles, setProfiles] = useState<IcpProfileDto[]>([]);
  const [loading, setLoading] = useState(false);
  const [savingOrg, setSavingOrg] = useState(false);
  const [creatingOrg, setCreatingOrg] = useState(false);
  const [inviting, setInviting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteName, setInviteName] = useState("");
  const [inviteRole, setInviteRole] = useState("sales_rep");

  const loadSettings = useCallback(async () => {
    if (isDemo) {
      setOrgName("GTMFlow Public Demo (Fictional)");
      setMembers(
        DEMO_TEAM_MEMBERS.map((m) => ({
          membership_id: m.id,
          user_id: m.id,
          email: m.email,
          full_name: m.name,
          role: m.role,
        }))
      );
      return;
    }

    setLoading(true);
    setError(null);
    const ctx = { token, organizationId, demoMode: isDemo };
    try {
      const [org, icpList] = await Promise.all([
        gtmflowApi.getCurrentOrganization(ctx),
        gtmflowApi.listIcpProfiles(ctx),
      ]);
      setOrgName(org.name);
      setProfiles(icpList);
      try {
        const mems = await gtmflowApi.listOrganizationMembers(ctx);
        setMembers(mems);
      } catch {
        setMembers([]);
      }
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to load workspace settings."
      );
    } finally {
      setLoading(false);
    }
  }, [isDemo, organizationId, token]);

  useEffect(() => {
    void loadSettings();
  }, [loadSettings]);

  async function handleSaveOrgName() {
    if (isDemo) {
      pushToast({
        variant: "info",
        title: "Demo Mode — Read Only",
        description: "Workspace settings cannot be mutated in public demo mode.",
      });
      return;
    }
    if (savingOrg || !orgName.trim()) return;
    setSavingOrg(true);
    try {
      const updated = await gtmflowApi.updateCurrentOrganization(
        { name: orgName.trim() },
        { token, organizationId, demoMode: isDemo }
      );
      setOrgName(updated.name);
      pushToast({
        variant: "success",
        title: "Workspace Updated",
        description: `Renamed workspace to ${updated.name}.`,
      });
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Update Failed",
        description: err instanceof ApiClientError ? err.message : "Could not update workspace.",
      });
    } finally {
      setSavingOrg(false);
    }
  }

  async function handleCreateWorkspace() {
    if (creatingOrg || !newOrgName.trim()) return;
    const activeToken = token || clerkTokenInput.trim();
    if (!activeToken) {
      pushToast({
        variant: "warning",
        title: "Clerk Session Required",
        description: "Provide a verified Clerk session token to create a workspace.",
      });
      return;
    }
    setCreatingOrg(true);
    try {
      const created = await gtmflowApi.createOrganization(
        { name: newOrgName.trim() },
        { token: activeToken, demoMode: false }
      );
      signIn(activeToken, created.id);
      setOrganizationId(created.id);
      setNewOrgName("");
      setClerkTokenInput("");
      pushToast({
        variant: "success",
        title: "Workspace Created",
        description: `Switched to ${created.name}.`,
      });
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Workspace Creation Failed",
        description: err instanceof ApiClientError ? err.message : "Could not create workspace.",
      });
    } finally {
      setCreatingOrg(false);
    }
  }

  async function handleInviteMember() {
    if (isDemo || inviting || !inviteEmail.trim() || !inviteName.trim()) return;
    setInviting(true);
    try {
      const added = await gtmflowApi.inviteOrganizationMember(
        {
          email: inviteEmail.trim(),
          full_name: inviteName.trim(),
          role: inviteRole,
        },
        { token, organizationId, demoMode: isDemo }
      );
      setMembers((prev) => [...prev, added]);
      setInviteEmail("");
      setInviteName("");
      pushToast({
        variant: "success",
        title: "Member Invited",
        description: `${added.email} added as ${added.role}.`,
      });
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Invite Failed",
        description: err instanceof ApiClientError ? err.message : "Could not invite member.",
      });
    } finally {
      setInviting(false);
    }
  }

  async function handleRoleChange(membershipId: string, role: string) {
    if (isDemo) return;
    try {
      const updated = await gtmflowApi.updateOrganizationMemberRole(
        membershipId,
        { role },
        { token, organizationId, demoMode: isDemo }
      );
      setMembers((prev) =>
        prev.map((m) => (m.membership_id === membershipId ? updated : m))
      );
      pushToast({
        variant: "success",
        title: "Role Updated",
        description: `${updated.email} is now ${updated.role}.`,
      });
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Role Update Failed",
        description: err instanceof ApiClientError ? err.message : "Could not update role.",
      });
    }
  }

  async function handleRemoveMember(membershipId: string) {
    if (isDemo) return;
    try {
      await gtmflowApi.removeOrganizationMember(membershipId, {
        token,
        organizationId,
        demoMode: isDemo,
      });
      setMembers((prev) => prev.filter((m) => m.membership_id !== membershipId));
      pushToast({ variant: "success", title: "Member Removed" });
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Remove Failed",
        description: err instanceof ApiClientError ? err.message : "Could not remove member.",
      });
    }
  }

  const memberCols: TableColumn<OrganizationMemberDto>[] = [
    {
      key: "full_name",
      header: "Member",
      render: (r) => <span className="font-semibold">{r.full_name ?? r.email}</span>,
    },
    {
      key: "email",
      header: "Email",
      render: (r) => <span className="text-xs text-[#78716C]">{r.email}</span>,
    },
    {
      key: "role",
      header: "Role",
      render: (r) =>
        isDemo ? (
          <StatusBadge variant={r.role === "admin" ? "brand" : "neutral"}>{r.role}</StatusBadge>
        ) : (
          <div className="w-44">
            <Dropdown
              value={r.role}
              onChange={(val) => void handleRoleChange(r.membership_id, val)}
              options={[
                { value: "admin", label: "Administrator" },
                { value: "gtm_ops_manager", label: "GTM Ops Manager" },
                { value: "sales_rep", label: "Sales Representative" },
              ]}
            />
          </div>
        ),
    },
    ...(!isDemo
      ? [
          {
            key: "actions",
            header: "",
            align: "right" as const,
            render: (r: OrganizationMemberDto) => (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => void handleRemoveMember(r.membership_id)}
                aria-label={`Remove ${r.email}`}
              >
                <Trash2 className="h-4 w-4 text-[#78716C]" />
              </Button>
            ),
          },
        ]
      : []),
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings"
        description="Manage workspace configuration, Clerk team roles, ICP profiles, and notifications."
        actions={
          !isDemo ? (
            <Button
              variant="outline"
              size="sm"
              leftIcon={<LogOut className="h-4 w-4" />}
              onClick={() => {
                signOut();
                pushToast({ variant: "info", title: "Signed Out", description: "Returned to Demo Mode." });
              }}
            >
              Sign Out
            </Button>
          ) : undefined
        }
      />

      {sessionExpired && (
        <ErrorState
          title="Session Expired"
          message="Your authentication session expired (401). Please sign in again with Clerk to continue."
        />
      )}

      {error && <ErrorState message={error} onRetry={() => void loadSettings()} />}

      <Tabs
        items={[
          { id: "workspace", label: "Workspace" },
          { id: "members", label: "Members & Roles" },
          { id: "icp", label: "ICP Profiles" },
          { id: "integrations", label: "API Integrations" },
          { id: "notifications", label: "Notifications" },
        ]}
        activeId={tab}
        onChange={setTab}
      />

      {tab === "workspace" && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <div>
                <CardTitle>Workspace Profile</CardTitle>
                <CardDescription>Tenant isolation is enforced by organization_id.</CardDescription>
              </div>
            </CardHeader>
            <CardContent className="space-y-4 max-w-md">
              <Input
                label="Organization Name"
                value={orgName}
                onChange={(e) => setOrgName(e.target.value)}
                disabled={isDemo || savingOrg}
              />
              <Button loading={savingOrg} onClick={() => void handleSaveOrgName()}>
                Save Changes
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div>
                <CardTitle>
                  {isDemo ? "Sign In with Clerk & Create Workspace" : "Create New Workspace"}
                </CardTitle>
                <CardDescription>
                  Create an isolated tenant workspace authenticated via Clerk.
                </CardDescription>
              </div>
            </CardHeader>
            <CardContent className="space-y-4 max-w-md">
              {isDemo && (
                <Input
                  type="password"
                  label="Clerk Session JWT"
                  placeholder="Paste Clerk JWT token..."
                  value={clerkTokenInput}
                  onChange={(e) => setClerkTokenInput(e.target.value)}
                />
              )}
              <Input
                label="New Workspace Name"
                placeholder="e.g. Acme Revenue Ops"
                value={newOrgName}
                onChange={(e) => setNewOrgName(e.target.value)}
              />
              <Button
                leftIcon={<Plus className="h-4 w-4" />}
                loading={creatingOrg}
                onClick={() => void handleCreateWorkspace()}
              >
                Create Workspace
              </Button>
            </CardContent>
          </Card>
        </div>
      )}

      {tab === "members" && (
        <div className="space-y-4">
          {!isDemo && (
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Invite Team Member</CardTitle>
                  <CardDescription>Assign Administrator, GTM Ops Manager, or Sales Rep role.</CardDescription>
                </div>
              </CardHeader>
              <CardContent className="flex flex-col gap-3 sm:flex-row sm:items-end">
                <div className="flex-1">
                  <Input
                    label="Full Name"
                    placeholder="Jordan Ops"
                    value={inviteName}
                    onChange={(e) => setInviteName(e.target.value)}
                  />
                </div>
                <div className="flex-1">
                  <Input
                    label="Work Email"
                    placeholder="jordan@company.com"
                    value={inviteEmail}
                    onChange={(e) => setInviteEmail(e.target.value)}
                  />
                </div>
                <div className="w-48">
                  <Dropdown
                    value={inviteRole}
                    onChange={setInviteRole}
                    options={[
                      { value: "admin", label: "Administrator" },
                      { value: "gtm_ops_manager", label: "GTM Ops Manager" },
                      { value: "sales_rep", label: "Sales Representative" },
                    ]}
                  />
                </div>
                <Button
                  leftIcon={<UserPlus className="h-4 w-4" />}
                  loading={inviting}
                  onClick={() => void handleInviteMember()}
                >
                  Invite
                </Button>
              </CardContent>
            </Card>
          )}
          {loading ? (
            <SkeletonTable rows={4} />
          ) : members.length === 0 ? (
            <EmptyState
              icon={<UserPlus className="h-6 w-6" />}
              title="No members visible"
              description="Administrator permissions are required to manage workspace members."
            />
          ) : (
            <DataTable columns={memberCols} data={members} rowKey={(r) => r.membership_id} />
          )}
        </div>
      )}

      {tab === "icp" && (
        <Card>
          <CardHeader>
            <div>
              <CardTitle>
                {isDemo
                  ? "Active ICP Profile: Core Mid-Market SaaS"
                  : `Configured ICP Profiles (${profiles.length})`}
              </CardTitle>
              <CardDescription>
                {isDemo
                  ? `Deterministic ruleset with ${DEMO_ICP_RULES.length} active criteria.`
                  : "Manage deterministic scoring rules and weights on the Lead Scoring page."}
              </CardDescription>
            </div>
            <StatusBadge variant="success">Active</StatusBadge>
          </CardHeader>
          <CardContent className="space-y-2 text-sm text-[#78716C]">
            {!isDemo &&
              profiles.map((p) => (
                <div
                  key={p.id}
                  className="flex items-center justify-between rounded-lg border border-[#E7E5E4] px-3 py-2"
                >
                  <span className="font-semibold text-[#1C1917]">{p.name}</span>
                  <StatusBadge variant={p.is_active ? "success" : "neutral"}>
                    {p.is_active ? "Active" : "Inactive"}
                  </StatusBadge>
                </div>
              ))}
            <Button variant="outline" size="sm" onClick={() => navigate("/lead-scoring")}>
              Configure ICP Rules
            </Button>
          </CardContent>
        </Card>
      )}

      {tab === "integrations" && (
        <Card>
          <CardHeader>
            <div>
              <CardTitle>External Integrations</CardTitle>
              <CardDescription>
                Secrets are stored strictly as encrypted credentials or environment variables.
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-2 text-sm text-[#78716C]">
            <p>• HubSpot OAuth &amp; Field Mapping: Managed on the CRM Integrations page.</p>
            <p>• Claude API &amp; Clerk JWT: Configured via server environment variables.</p>
            <Button variant="outline" size="sm" onClick={() => navigate("/integrations")}>
              Open CRM Integrations
            </Button>
          </CardContent>
        </Card>
      )}

      {tab === "notifications" && (
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Notification Preferences</CardTitle>
              <CardDescription>
                Approval requests, CRM sync failures, and dead-letter job alerts.
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="text-sm text-[#78716C]">
            Resend transactional email alerts are dispatched when `RESEND_API_KEY` is configured;
            in-app notifications are always recorded in the Activity Center.
          </CardContent>
        </Card>
      )}
    </div>
  );
}
