import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  Activity,
  Bell,
  Briefcase,
  Building2,
  CheckSquare,
  ChevronRight,
  Cpu,
  FileSpreadsheet,
  Flame,
  Gauge,
  History,
  LayoutDashboard,
  Link2,
  Menu,
  Settings,
  Sparkles,
  UserCheck,
  Users,
  Workflow,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useAuthSession } from "@/app/AuthSessionContext";
import {
  Button,
  Dropdown,
  Modal,
  SearchField,
  StatusBadge,
  Tooltip,
} from "@/components/ui";
import {
  DEMO_ACCOUNTS,
  DEMO_NOTIFICATIONS,
  DEMO_WORKSPACES,
} from "@/data/demo/demoWorkspace";

export interface NavItem {
  label: string;
  path: string;
  icon: typeof LayoutDashboard;
  badge?: string;
}

export const SIDEBAR_NAV: NavItem[] = [
  { label: "Overview", path: "/", icon: LayoutDashboard },
  { label: "Accounts", path: "/accounts", icon: Building2 },
  { label: "Contacts", path: "/contacts", icon: Users },
  { label: "Imports", path: "/imports", icon: FileSpreadsheet },
  { label: "Lead Scoring", path: "/lead-scoring", icon: Gauge },
  { label: "AI Research", path: "/ai-research", icon: Sparkles },
  { label: "Approvals", path: "/approvals", icon: CheckSquare, badge: "3" },
  { label: "Automations", path: "/automations", icon: Workflow },
  { label: "Activity Center", path: "/activity", icon: Activity },
  { label: "CRM Integrations", path: "/integrations", icon: Link2 },
  { label: "Background Jobs", path: "/jobs", icon: Cpu },
  { label: "Audit Logs", path: "/audit-logs", icon: History },
  { label: "Settings", path: "/settings", icon: Settings },
];

export function AppLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const { isDemo } = useAuthSession();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [workspace, setWorkspace] = useState(DEMO_WORKSPACES[0].value);
  const [globalSearch, setGlobalSearch] = useState("");
  const [searchModalOpen, setSearchModalOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);

  const currentNav =
    SIDEBAR_NAV.find((item) => item.path === location.pathname) ?? SIDEBAR_NAV[0];

  const unreadCount = DEMO_NOTIFICATIONS.filter((n) => n.unread).length;

  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchModalOpen(true);
      }
    }
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, []);

  const filteredSearchAccounts = DEMO_ACCOUNTS.filter(
    (acc) =>
      acc.name.toLowerCase().includes(globalSearch.toLowerCase()) ||
      acc.domain.toLowerCase().includes(globalSearch.toLowerCase()) ||
      acc.industry.toLowerCase().includes(globalSearch.toLowerCase())
  );

  const sidebarContent = (
    <div className="flex h-full flex-col bg-white border-r border-[#E7E5E4]">
      <div className="flex h-16 items-center justify-between border-b border-[#E7E5E4] px-5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-[#F97316] to-[#EA580C] text-white shadow-sm">
            <Flame className="h-5 w-5" />
          </div>
          <div>
            <span className="font-heading text-base font-extrabold tracking-tight text-[#1C1917]">
              GTMFlow
            </span>
            <span className="block text-[10px] font-semibold uppercase tracking-wider text-[#F97316]">
              AI Sales Agent
            </span>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setMobileNavOpen(false)}
          aria-label="Close navigation"
          className="rounded-lg p-1.5 text-[#78716C] hover:bg-[#FFF7ED] lg:hidden"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav aria-label="Primary navigation" className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
        {SIDEBAR_NAV.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.path}
              to={item.path}
              end={item.path === "/"}
              onClick={() => setMobileNavOpen(false)}
              className={({ isActive }) =>
                cn(
                  "flex items-center justify-between rounded-xl px-3 py-2 text-sm font-medium transition-colors",
                  isActive
                    ? "bg-[#FFEDD5] text-[#EA580C] font-semibold"
                    : "text-[#78716C] hover:bg-[#FFF7ED] hover:text-[#1C1917]"
                )
              }
            >
              <span className="flex items-center gap-2.5">
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{item.label}</span>
              </span>
              {item.badge && (
                <span className="rounded-full bg-[#F97316] px-2 py-0.5 text-[11px] font-semibold text-white">
                  {item.badge}
                </span>
              )}
            </NavLink>
          );
        })}
      </nav>

      <div className="border-t border-[#E7E5E4] p-3">
        <div className="rounded-xl border border-[#FDBA74]/60 bg-gradient-to-br from-[#FFF7ED] to-[#FFEDD5]/60 p-3">
          <div className="flex items-center gap-2 text-xs font-semibold text-[#EA580C]">
            <UserCheck className="h-4 w-4 shrink-0" />
            <span>Human-in-the-Loop Active</span>
          </div>
          <p className="mt-1 text-[11px] leading-relaxed text-[#78716C]">
            AI scores &amp; signals never sync to HubSpot without human approval.
          </p>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#FFF7ED] text-[#1C1917]">
      {/* Fixed Desktop Sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 lg:block">{sidebarContent}</aside>

      {/* Mobile Sidebar Drawer */}
      {mobileNavOpen && (
        <div
          className="fixed inset-0 z-50 flex lg:hidden bg-[#1C1917]/40 backdrop-blur-[1px]"
          onClick={() => setMobileNavOpen(false)}
        >
          <div className="w-64 h-full" onClick={(e) => e.stopPropagation()}>
            {sidebarContent}
          </div>
        </div>
      )}

      {/* Main Content Area */}
      <div className="lg:pl-64 flex min-h-screen flex-col">
        {/* Top Navigation Bar */}
        <header className="sticky top-0 z-20 border-b border-[#E7E5E4] bg-white/95 backdrop-blur-sm">
          <div className="flex h-16 items-center justify-between gap-4 px-4 sm:px-6">
            <div className="flex items-center gap-3 min-w-0">
              <button
                type="button"
                onClick={() => setMobileNavOpen(true)}
                aria-label="Open navigation menu"
                className="rounded-lg border border-[#E7E5E4] p-2 text-[#78716C] hover:bg-[#FFF7ED] lg:hidden"
              >
                <Menu className="h-4 w-4" />
              </button>

              {/* Global Search Trigger */}
              <div className="w-48 sm:w-72 md:w-80">
                <SearchField
                  value={globalSearch}
                  onValueChange={(val) => {
                    setGlobalSearch(val);
                    if (!searchModalOpen && val.trim().length > 0) {
                      setSearchModalOpen(true);
                    }
                  }}
                  onFocus={() => setSearchModalOpen(true)}
                  placeholder="Search accounts, domains..."
                  shortcutHint="⌘K"
                  aria-label="Global search"
                />
              </div>
            </div>

            <div className="flex items-center gap-2.5 sm:gap-3">
              {isDemo && (
                <>
                  <Tooltip content="Public demo data is 100% fictional & read-only" position="bottom">
                    <StatusBadge variant="brand" className="hidden md:inline-flex">
                      Fictional Demo · Read-Only
                    </StatusBadge>
                  </Tooltip>
                  <Button
                    size="sm"
                    variant="primary"
                    className="whitespace-nowrap shrink-0"
                    onClick={() => navigate("/settings")}
                  >
                    Sign Up / Create Workspace
                  </Button>
                </>
              )}

              {/* Workspace Selector */}
              <div className="hidden sm:block w-52">
                <Dropdown
                  options={DEMO_WORKSPACES.map((w) => ({
                    ...w,
                    icon: <Briefcase className="h-4 w-4 text-[#F97316]" />,
                  }))}
                  value={workspace}
                  onChange={setWorkspace}
                  align="right"
                />
              </div>

              {/* Notifications */}
              <div className="relative">
                <button
                  type="button"
                  onClick={() => {
                    setNotifOpen((p) => !p);
                    setProfileOpen(false);
                  }}
                  aria-label="Notifications"
                  className="relative flex h-9 w-9 items-center justify-center rounded-lg border border-[#E7E5E4] bg-white text-[#78716C] hover:bg-[#FFF7ED] hover:text-[#1C1917]"
                >
                  <Bell className="h-4 w-4" />
                  {unreadCount > 0 && (
                    <span className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-[#F97316] text-[10px] font-bold text-white">
                      {unreadCount}
                    </span>
                  )}
                </button>

                {notifOpen && (
                  <div className="absolute right-0 z-40 mt-2 w-80 rounded-xl border border-[#E7E5E4] bg-white p-2 shadow-elevated">
                    <div className="flex items-center justify-between px-2.5 py-2 border-b border-[#E7E5E4]">
                      <span className="font-heading text-sm font-bold text-[#1C1917]">
                        Notifications
                      </span>
                      <StatusBadge variant="brand" dot={false}>
                        {unreadCount} new
                      </StatusBadge>
                    </div>
                    <div className="divide-y divide-[#E7E5E4]">
                      {DEMO_NOTIFICATIONS.map((n) => (
                        <div key={n.id} className="px-2.5 py-2.5 hover:bg-[#FFF7ED]/50 rounded-lg">
                          <div className="flex items-center justify-between gap-2">
                            <p className="text-xs font-semibold text-[#1C1917]">{n.title}</p>
                            <span className="text-[11px] text-[#78716C]">{n.time}</span>
                          </div>
                          <p className="mt-0.5 text-xs text-[#78716C]">{n.detail}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {/* User Profile */}
              <div className="relative">
                <button
                  type="button"
                  onClick={() => {
                    setProfileOpen((p) => !p);
                    setNotifOpen(false);
                  }}
                  aria-label="User profile menu"
                  className="flex items-center gap-2 rounded-lg border border-[#E7E5E4] bg-white px-2.5 py-1.5 hover:bg-[#FFF7ED]"
                >
                  <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[#FFEDD5] text-xs font-bold text-[#EA580C]">
                    AK
                  </span>
                  <span className="hidden text-left text-xs md:block">
                    <span className="block font-semibold text-[#1C1917]">Alex Kim</span>
                    <span className="block text-[10px] text-[#78716C]">RevOps Admin</span>
                  </span>
                </button>

                {profileOpen && (
                  <div className="absolute right-0 z-40 mt-2 w-52 rounded-xl border border-[#E7E5E4] bg-white p-1.5 shadow-elevated">
                    <div className="px-3 py-2 border-b border-[#E7E5E4]">
                      <p className="text-xs font-semibold text-[#1C1917]">Alex Kim</p>
                      <p className="text-[11px] text-[#78716C]">alex.kim@demo.gtmflow</p>
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setProfileOpen(false);
                        navigate("/settings");
                      }}
                      className="mt-1 flex w-full items-center rounded-lg px-3 py-2 text-left text-xs font-medium text-[#1C1917] hover:bg-[#FFF7ED]"
                    >
                      Workspace Settings
                    </button>
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Breadcrumb Bar */}
          <div className="flex items-center justify-between border-t border-[#E7E5E4]/80 bg-[#FFF7ED]/50 px-4 py-2 sm:px-6">
            <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-xs text-[#78716C]">
              <span className="font-medium text-[#78716C]">GTMFlow</span>
              <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="font-semibold text-[#1C1917]">{currentNav.label}</span>
            </nav>
            <span className="text-[11px] text-[#78716C]">
              Fictional Demo Data · Isolated from Production API
            </span>
          </div>
        </header>

        {/* Main Workspace */}
        <main className="flex-1 p-4 sm:p-6 lg:p-8">
          <div className="mx-auto max-w-7xl">
            <Outlet />
          </div>
        </main>
      </div>

      {/* Global Search Modal */}
      <Modal
        open={searchModalOpen}
        onClose={() => setSearchModalOpen(false)}
        title="Global Search"
        description="Search fictional demo accounts by name, domain, or industry."
        size="md"
      >
        <div className="space-y-4">
          <SearchField
            value={globalSearch}
            onValueChange={setGlobalSearch}
            placeholder="Type e.g. Northstar, VerveCloud, DevOps..."
            autoFocus
          />
          <div className="max-h-64 overflow-y-auto divide-y divide-[#E7E5E4] rounded-xl border border-[#E7E5E4]">
            {filteredSearchAccounts.length > 0 ? (
              filteredSearchAccounts.map((acc) => (
                <button
                  key={acc.id}
                  type="button"
                  onClick={() => {
                    setSearchModalOpen(false);
                    navigate("/accounts");
                  }}
                  className="flex w-full items-center justify-between px-4 py-3 text-left hover:bg-[#FFF7ED]"
                >
                  <div>
                    <p className="text-sm font-semibold text-[#1C1917]">{acc.name}</p>
                    <p className="text-xs text-[#78716C]">
                      {acc.domain} · {acc.industry}
                    </p>
                  </div>
                  <StatusBadge variant={acc.icpTier === "A" ? "success" : "brand"}>
                    ICP {acc.icpScore} · Tier {acc.icpTier}
                  </StatusBadge>
                </button>
              ))
            ) : (
              <p className="px-4 py-6 text-center text-sm text-[#78716C]">
                No matching fictional accounts found.
              </p>
            )}
          </div>
        </div>
      </Modal>
    </div>
  );
}
