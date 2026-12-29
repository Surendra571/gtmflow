import { fireEvent, render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AuthSessionProvider } from "@/app/AuthSessionContext";
import { routes } from "@/app/router";
import { Button, EmptyState, ErrorState, StatusBadge, ToastProvider } from "@/components/ui";

function renderRoute(
  path: string,
  auth?: { token: string; organizationId: string; isDemo: boolean }
) {
  const memRouter = createMemoryRouter(routes, { initialEntries: [path] });
  return render(
    <AuthSessionProvider value={auth}>
      <ToastProvider>
        <RouterProvider router={memRouter} />
      </ToastProvider>
    </AuthSessionProvider>
  );
}

describe("GTMFlow UI Components, Forms, Approvals & Imports", () => {
  it("renders UI primitives with loading, empty, and error retry behaviors", () => {
    const onRetry = vi.fn();
    render(
      <div>
        <Button loading>Saving</Button>
        <StatusBadge variant="success">Qualified</StatusBadge>
        <EmptyState icon={<span>*</span>} title="No records" description="Import a CSV." />
        <ErrorState title="Sync Error" message="Failed to fetch." onRetry={onRetry} />
      </div>
    );

    expect(screen.getByRole("button", { name: /Saving/i })).toBeDisabled();
    expect(screen.getByText("Qualified")).toBeInTheDocument();
    expect(screen.getByText("No records")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^Retry$/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("validates form submission on AccountsPage create modal", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers({ "content-type": "application/json" }),
      json: async () => ({ items: [], total: 0, page: 1, page_size: 20, total_pages: 1 }),
    });
    vi.stubGlobal("fetch", fetchMock);

    renderRoute("/accounts", {
      token: "jwt-1",
      organizationId: "org-1",
      isDemo: false,
    });

    const addBtn = await screen.findByRole("button", { name: /Add Account/i });
    fireEvent.click(addBtn);

    const saveBtn = await screen.findByRole("button", { name: /Save Account/i });
    expect(saveBtn).toBeDisabled();
    const nameInput = screen.getByLabelText(/Company Name/i);
    fireEvent.change(nameInput, { target: { value: "Validated Corp" } });
    expect(saveBtn).not.toBeDisabled();
    vi.unstubAllGlobals();
  });

  it("executes approval decision workflow in authenticated mode", async () => {
    const fetchMock = vi.fn().mockImplementation(async (url: string, init?: RequestInit) => {
      if (url.includes("/decision") && init?.method === "POST") {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({
            id: "apr-1",
            status: "approved",
          }),
        };
      }
      if (url.includes("/api/v1/approvals/apr-1")) {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({
            id: "apr-1",
            organization_id: "org-1",
            account_id: "acc-1",
            account_name: "Apex Robotics",
            account_domain: "apexrobotics.example",
            icp_score: 91,
            icp_tier: "A",
            approval_type: "crm_sync",
            status: "pending_review",
            assigned_reviewer_id: null,
            assigned_reviewer_name: null,
            summary: "Ready for HubSpot sync",
            crm_sync_eligible: false,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            ai_research: null,
            sources: [],
            buying_signals: [],
            proposed_changes_json: {},
            icp_breakdown_json: {},
            history: [],
          }),
        };
      }
      if (url.includes("/api/v1/approvals")) {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({
            items: [
              {
                id: "apr-1",
                organization_id: "org-1",
                account_id: "acc-1",
                account_name: "Apex Robotics",
                account_domain: "apexrobotics.example",
                icp_score: 91,
                icp_tier: "A",
                approval_type: "crm_sync",
                status: "pending_review",
                assigned_reviewer_id: null,
                assigned_reviewer_name: null,
                summary: "Ready for HubSpot sync",
                crm_sync_eligible: false,
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
              },
            ],
            total: 1,
            page: 1,
            page_size: 20,
            total_pages: 1,
          }),
        };
      }
      return {
        ok: true,
        status: 200,
        headers: new Headers({ "content-type": "application/json" }),
        json: async () => ({ items: [] }),
      };
    });
    vi.stubGlobal("fetch", fetchMock);

    renderRoute("/approvals", {
      token: "jwt-1",
      organizationId: "org-1",
      isDemo: false,
    });

    const row = await screen.findByText("Apex Robotics");
    fireEvent.click(row);

    const approveBtn = await screen.findByRole("button", { name: /Approve for CRM Sync/i });
    fireEvent.click(approveBtn);

    const confirmBtn = await screen.findByRole("button", { name: /Confirm Decision/i });
    fireEvent.click(confirmBtn);

    expect(
      fetchMock.mock.calls.some(([u]) => String(u).includes("/api/v1/approvals/apr-1/decision"))
    ).toBe(true);
    vi.unstubAllGlobals();
  });

  it("uploads CSV and confirms mapping on ImportsPage in authenticated mode", async () => {
    const fetchMock = vi.fn().mockImplementation(async (url: string) => {
      if (url.includes("/api/v1/imports/upload")) {
        return {
          ok: true,
          status: 201,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({
            batch_id: "batch-1",
            filename: "prospects.csv",
            total_rows: 1,
            headers: ["company_name", "domain"],
            preview_rows: [{ company_name: "Apex Robotics", domain: "apex.example" }],
            suggested_mapping: { company_name: "company_name", domain: "domain" },
            r2_stored: false,
          }),
        };
      }
      if (url.includes("/api/v1/imports/batch-1/confirm")) {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({
            id: "batch-1",
            filename: "prospects.csv",
            status: "mapped",
            import_type: "accounts",
            duplicate_strategy: "skip",
            total_rows: 1,
            processed_rows: 0,
            valid_rows: 0,
            duplicate_rows: 0,
            error_rows: 0,
            progress: 0,
            job_id: "job-1",
            created_at: new Date().toISOString(),
            completed_at: null,
          }),
        };
      }
      return {
        ok: true,
        status: 200,
        headers: new Headers({ "content-type": "application/json" }),
        json: async () => ({ items: [], total: 0, page: 1, page_size: 20, total_pages: 1 }),
      };
    });
    vi.stubGlobal("fetch", fetchMock);

    renderRoute("/imports", {
      token: "jwt-1",
      organizationId: "org-1",
      isDemo: false,
    });

    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    expect(input).not.toBeNull();
    const file = new File(["company_name,domain\nApex,apex.example\n"], "prospects.csv", {
      type: "text/csv",
    });
    fireEvent.change(input, { target: { files: [file] } });

    expect(await screen.findByText(/Column Mapping & Strategy/i)).toBeInTheDocument();
    const startBtn = await screen.findByRole("button", { name: /Confirm & Start Import/i });
    fireEvent.click(startBtn);

    expect(
      fetchMock.mock.calls.some(([u]) => String(u).includes("/api/v1/imports/batch-1/confirm"))
    ).toBe(true);
    vi.unstubAllGlobals();
  });
});
