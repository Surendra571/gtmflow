import { createBrowserRouter, type RouteObject } from "react-router-dom";
import { AppLayout } from "@/layouts/AppLayout";
import { OverviewPage } from "@/pages/OverviewPage";
import { AccountsPage } from "@/pages/AccountsPage";
import { ContactsPage } from "@/pages/ContactsPage";
import { ImportsPage } from "@/pages/ImportsPage";
import { LeadScoringPage } from "@/pages/LeadScoringPage";
import { AiResearchPage } from "@/pages/AiResearchPage";
import { ApprovalsPage } from "@/pages/ApprovalsPage";
import { AutomationsPage } from "@/pages/AutomationsPage";
import { ActivityCenterPage } from "@/pages/ActivityCenterPage";
import { CrmIntegrationsPage } from "@/pages/CrmIntegrationsPage";
import { BackgroundJobsPage } from "@/pages/BackgroundJobsPage";
import { AuditLogsPage } from "@/pages/AuditLogsPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { NotFoundPage } from "@/pages/NotFoundPage";

export const routes: RouteObject[] = [
  {
    path: "/",
    element: <AppLayout />,
    children: [
      { index: true, element: <OverviewPage /> },
      { path: "accounts", element: <AccountsPage /> },
      { path: "contacts", element: <ContactsPage /> },
      { path: "imports", element: <ImportsPage /> },
      { path: "lead-scoring", element: <LeadScoringPage /> },
      { path: "ai-research", element: <AiResearchPage /> },
      { path: "approvals", element: <ApprovalsPage /> },
      { path: "automations", element: <AutomationsPage /> },
      { path: "activity", element: <ActivityCenterPage /> },
      { path: "integrations", element: <CrmIntegrationsPage /> },
      { path: "jobs", element: <BackgroundJobsPage /> },
      { path: "audit-logs", element: <AuditLogsPage /> },
      { path: "settings", element: <SettingsPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];

export const router = createBrowserRouter(routes);
