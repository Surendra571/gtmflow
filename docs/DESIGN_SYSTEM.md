# GTMFlow — Frontend Design System

## 1. Design Direction

GTMFlow uses a **warm orange AI Sales Agent dashboard** aesthetic: crisp white surfaces layered over a warm cream canvas (`#FFF7ED`), high-contrast espresso typography (`#1C1917`), and disciplined `#F97316` orange accents reserved for primary actions, active navigation, and AI/ICP highlights.

---

## 2. Color Tokens

| Token | Hex | Usage |
|---|---|---|
| Primary Orange | `#F97316` | Primary CTAs, active tab indicators, focus rings, key brand accents |
| Primary Hover | `#EA580C` | Primary button hover, active sidebar text, badge emphasis |
| Light Orange | `#FFEDD5` | Active sidebar pill, icon containers, secondary button fill |
| Background | `#FFF7ED` | App canvas background, subtle table header tint |
| Card Surface | `#FFFFFF` | Cards, tables, drawers, modals, topbar, sidebar |
| Main Text | `#1C1917` | Headings, table cells, primary labels |
| Secondary Text | `#78716C` | Descriptions, metadata, table headers, muted labels |
| Border | `#E7E5E4` | Card borders, dividers, input borders |
| Success | `#16A34A` | Approved status, positive deltas, matched ICP rules |
| Warning | `#D97706` | Pending human review, duplicate warnings |
| Error | `#DC2626` | Rejected status, sync failures, form validation errors |
| Information | `#2563EB` | Synced CRM state, informational toasts |

---

## 3. Typography

- **Headings**: `Manrope` (`font-heading`, weights `600`, `700`, `800`, tight `-0.02em` tracking).
- **Body & Interface**: `Inter` (`font-sans`, weights `400`, `500`, `600`, `700`).
- Loaded via Google Fonts in `frontend/index.html` and mapped in `frontend/tailwind.config.js`.

---

## 4. Main Application Layout (`src/layouts/AppLayout.tsx`)

- **Fixed Left Sidebar** (`w-64` on desktop, slide-over drawer on mobile) containing all 13 sections in order:
  1. Overview (`/`)
  2. Accounts (`/accounts`)
  3. Contacts (`/contacts`)
  4. Imports (`/imports`)
  5. Lead Scoring (`/lead-scoring`)
  6. AI Research (`/ai-research`)
  7. Approvals (`/approvals`)
  8. Automations (`/automations`)
  9. Activity Center (`/activity`)
  10. CRM Integrations (`/integrations`)
  11. Background Jobs (`/jobs`)
  12. Audit Logs (`/audit-logs`)
  13. Settings (`/settings`)
- **Top Navigation Bar**: Global search (`⌘K` shortcut + search modal), Demo Mode read-only badge, Workspace selector dropdown, Notifications popover, User profile menu, and Breadcrumb bar.

---

## 5. Reusable UI Component Library (`src/components/ui/`)

All components are exported from `src/components/ui/index.ts`:
- `Button` (`primary`, `secondary`, `outline`, `ghost`, `danger`; `sm`/`md`/`lg`; `loading`)
- `Input` & `SearchField` (labels, hints, validation errors, clear button, keyboard shortcut badge)
- `Dropdown` (accessible listbox with keyboard Escape & click-outside handling)
- `StatusBadge` (`brand`, `success`, `warning`, `error`, `info`, `neutral`)
- `Card`, `CardHeader`, `CardTitle`, `CardDescription`, `CardContent`, `CardFooter`, `StatCard`
- `DataTable` (sortable columns, row click, responsive horizontal scroll, empty state slot)
- `Modal` & `Drawer` (accessible dialogs with Escape key & backdrop dismissal)
- `Tabs` (with optional count badges and active orange indicator)
- `Tooltip` (hover & focus accessible)
- `Pagination` (item range + page controls)
- `ToastProvider` & `useToast` (auto-dismissing semantic toast notifications)
- `EmptyState`, `Skeleton` / `SkeletonCard` / `SkeletonTable`, `ErrorState`

---

## 6. Demo Data Isolation

All visual-development data lives exclusively in `src/data/demo/demoWorkspace.ts` with 100% fictional B2B companies (*Northstar Logistics AI*, *VerveCloud Security*, *Kestrel BioAnalytics*, etc.). It is completely decoupled from `src/services/apiClient.ts` so real API integration replaces only the data hooks without touching design system components.
