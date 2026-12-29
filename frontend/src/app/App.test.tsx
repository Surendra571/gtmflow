import { render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import App from "@/App";
import { AuthSessionProvider } from "@/app/AuthSessionContext";
import { ToastProvider } from "@/components/ui";
import { routes } from "@/app/router";

function renderRoute(path: string, auth?: { token: string; organizationId: string; isDemo: boolean }) {
  const memRouter = createMemoryRouter(routes, { initialEntries: [path] });
  return render(
    <AuthSessionProvider value={auth}>
      <ToastProvider>
        <RouterProvider router={memRouter} />
      </ToastProvider>
    </AuthSessionProvider>
  );
}

describe("GTMFlow Frontend Pages", () => {
  it("renders Overview dashboard with KPIs, analytics, and operational panels", async () => {
    render(<App />);

    expect(await screen.findByText(/Welcome back, Alex/i)).toBeInTheDocument();
    expect(screen.getByText(/Total Accounts/i)).toBeInTheDocument();
    expect(screen.getByText(/CRM Sync Rate/i)).toBeInTheDocument();
    expect(screen.getByText(/Lead Qualification Trend/i)).toBeInTheDocument();
    expect(screen.getByText(/AI Agent Activity/i)).toBeInTheDocument();
  });

  it("loads Accounts and Contacts from real API in authenticated mode without demo data", async () => {
    const fetchMock = vi.fn().mockImplementation(async (url: string) => {
      if (url.includes("/api/v1/accounts")) {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({
            items: [
              {
                id: "real-acc-1",
                organization_id: "real-org-1",
                name: "Live Production Account",
                normalized_name: "live production account",
                domain: "liveprod.example",
                normalized_domain: "liveprod.example",
                website_url: "https://liveprod.example",
                industry: "FinTech",
                employee_count: 150,
                employee_range: "50-250",
                hq_country: "United States",
                hq_city: "New York",
                description: null,
                qualification_status: "qualified",
                enrichment_status: "completed",
                last_enriched_at: null,
                icp_score: 88,
                icp_tier: "A",
                approval_status: "approved",
                sync_status: "synced",
                created_at: "2026-12-29T00:00:00Z",
                updated_at: "2026-12-29T00:00:00Z",
              },
            ],
            total: 1,
            page: 1,
            page_size: 10,
            total_pages: 1,
          }),
        };
      }
      return {
        ok: true,
        status: 200,
        headers: new Headers({ "content-type": "application/json" }),
        json: async () => ({
          items: [
            {
              id: "real-cnt-1",
              organization_id: "real-org-1",
              first_name: "Real",
              last_name: "Buyer",
              email: "real.buyer@liveprod.example",
              normalized_email: "real.buyer@liveprod.example",
              title: "VP Sales",
              department: "Revenue",
              seniority: "VP",
              phone: null,
              linkedin_url: null,
              contact_status: "verified",
              account_id: "real-acc-1",
              account_name: "Live Production Account",
              created_at: "2026-12-29T00:00:00Z",
              updated_at: "2026-12-29T00:00:00Z",
            },
          ],
          total: 1,
          page: 1,
          page_size: 10,
          total_pages: 1,
        }),
      };
    });
    vi.stubGlobal("fetch", fetchMock);

    const auth = { token: "jwt_live_token", organizationId: "real-org-1", isDemo: false };
    const { unmount } = renderRoute("/accounts", auth);
    expect(await screen.findByText(/Live Production Account/i)).toBeInTheDocument();
    expect(screen.queryByText(/Northstar Logistics AI/i)).not.toBeInTheDocument();
    unmount();

    renderRoute("/contacts", auth);
    expect(await screen.findByText(/Real Buyer/i)).toBeInTheDocument();
    expect(screen.queryByText(/Maya Patel/i)).not.toBeInTheDocument();

    vi.unstubAllGlobals();
  });

  it("renders all other routed pages cleanly", async () => {
    const cases: [string, RegExp][] = [
      ["/imports", /Import Batch History/i],
      ["/lead-scoring", /ICP Rules & Weight Configuration/i],
      ["/ai-research", /Suggested Outreach Angle/i],
      ["/approvals", /Human-in-the-loop review gate/i],
      ["/automations", /Create Workflow/i],
      ["/activity", /Event Timeline/i],
      ["/integrations", /HubSpot Connection/i],
      ["/jobs", /EMEA_Security_Targets\.xlsx/i],
      ["/audit-logs", /Immutable security, human approval/i],
      ["/settings", /Workspace Profile/i],
    ];

    for (const [path, matcher] of cases) {
      const { unmount } = renderRoute(path);
      expect(await screen.findByText(matcher)).toBeInTheDocument();
      unmount();
    }
  });

  it("loads authenticated Overview and Settings and handles 401 expired sessions", async () => {
    const fetchMock = vi.fn().mockImplementation(async (url: string) => {
      if (url.includes("/api/v1/organizations/current/members")) {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => [],
        };
      }
      if (url.includes("/api/v1/organizations/current")) {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({
            id: "org-live-1",
            name: "Live Customer Workspace",
            slug: "live-customer",
            is_demo: false,
          }),
        };
      }
      if (url.includes("/api/v1/accounts")) {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({ items: [], total: 12, page: 1, page_size: 25, total_pages: 1 }),
        };
      }
      if (url.includes("/api/v1/contacts")) {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({ items: [], total: 34, page: 1, page_size: 1, total_pages: 1 }),
        };
      }
      if (url.includes("/api/v1/approvals")) {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({ items: [], total: 2, page: 1, page_size: 20, total_pages: 1 }),
        };
      }
      if (url.includes("/api/v1/monitoring/summary")) {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({
            api_status: "ok",
            database_status: "connected",
            worker_health: {
              status: "healthy",
              redis_reachable: true,
              redis_error: null,
              active_workers: ["w1"],
              worker_count: 1,
              queue_counts: {},
              outbox_pending: 0,
              outbox_dead_letter: 0,
              checked_at: new Date().toISOString(),
            },
            jobs: { total: 0 },
            imports: {
              total_batches: 0,
              completed_batches: 0,
              failed_batches: 0,
              total_valid_rows: 0,
              total_error_rows: 0,
            },
            crm_sync: { total_syncs: 4, succeeded: 3, failed: 1 },
            ai_research: { total_runs: 2, completed: 2, failed: 0, avg_latency_ms: 300, total_tokens: 900 },
            integration_errors: [],
          }),
        };
      }
      if (url.includes("/api/v1/scoring/profiles")) {
        return {
          ok: false,
          status: 401,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({
            error: { code: "TOKEN_EXPIRED", message: "JWT expired" },
          }),
        };
      }
      return {
        ok: true,
        status: 200,
        headers: new Headers({ "content-type": "application/json" }),
        json: async () => ({}),
      };
    });
    vi.stubGlobal("fetch", fetchMock);

    const { unmount } = renderRoute("/", {
      token: "valid-jwt",
      organizationId: "org-live-1",
      isDemo: false,
    });
    expect(await screen.findByText(/Live Customer Workspace Overview/i)).toBeInTheDocument();
    expect(await screen.findByText("75%")).toBeInTheDocument();
    // Regression: authenticated Overview must never leak fictional demo accounts or workflows
    expect(screen.queryByText("SecureStack Technologies")).not.toBeInTheDocument();
    expect(screen.queryByText("Tier-A Claude AI Research")).not.toBeInTheDocument();
    unmount();

    // 401 on Settings triggers Session Expired banner
    renderRoute("/settings", {
      token: "expired-jwt",
      organizationId: "org-live-1",
      isDemo: false,
    });
    expect(
      await screen.findByText(/Your authentication session expired \(401\)/i)
    ).toBeInTheDocument();
    vi.unstubAllGlobals();
  });
});
