import { useCallback, useEffect, useState } from "react";
import { Plus, Trash2, Users } from "lucide-react";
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
  useToast,
  type TableColumn,
} from "@/components/ui";
import { useAuthSession } from "@/app/AuthSessionContext";
import { DEMO_CONTACTS } from "@/data/demo/pagesDemoData";
import { ApiClientError } from "@/services/apiClient";
import { gtmflowApi, type ContactDto } from "@/services/gtmflowApi";

interface ContactRow {
  id: string;
  name: string;
  email: string;
  title: string;
  department: string;
  seniority: string;
  companyName: string;
  status: string;
}

function mapDtoToRow(dto: ContactDto): ContactRow {
  const fullName = [dto.first_name, dto.last_name].filter(Boolean).join(" ") || "Unnamed Contact";
  return {
    id: dto.id,
    name: fullName,
    email: dto.normalized_email ?? dto.email ?? "—",
    title: dto.title ?? "—",
    department: dto.department ?? "—",
    seniority: dto.seniority ?? "—",
    companyName: dto.account_name ?? "Unlinked",
    status: dto.contact_status,
  };
}

export function ContactsPage() {
  const { pushToast } = useToast();
  const { token, organizationId, isDemo } = useAuthSession();

  const [search, setSearch] = useState("");
  const [department, setDepartment] = useState("all");
  const [seniority, setSeniority] = useState("all");
  const [page, setPage] = useState(1);

  const [rows, setRows] = useState<ContactRow[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [selected, setSelected] = useState<ContactRow | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [email, setEmail] = useState("");
  const [title, setTitle] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const pageSize = 10;

  const loadContacts = useCallback(async () => {
    if (isDemo) {
      const q = search.toLowerCase();
      const filtered = DEMO_CONTACTS.filter((c) => {
        const mSearch =
          c.name.toLowerCase().includes(q) ||
          c.email.toLowerCase().includes(q) ||
          c.title.toLowerCase().includes(q);
        const mDept = department === "all" || c.department === department;
        const mSen = seniority === "all" || c.seniority === seniority;
        return mSearch && mDept && mSen;
      });
      setRows(filtered);
      setTotal(filtered.length);
      setTotalPages(1);
      setError(null);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const resp = await gtmflowApi.listContacts(
        {
          page,
          page_size: pageSize,
          search: search || undefined,
          department: department !== "all" ? department : undefined,
          seniority: seniority !== "all" ? seniority : undefined,
        },
        { token, organizationId }
      );
      setRows(resp.items.map(mapDtoToRow));
      setTotal(resp.total);
      setTotalPages(resp.total_pages);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load contacts.");
      setRows([]);
    } finally {
      setLoading(false);
    }
  }, [isDemo, token, organizationId, page, search, department, seniority]);

  useEffect(() => {
    void loadContacts();
  }, [loadContacts]);

  async function handleCreateContact() {
    if (isDemo) {
      pushToast({
        variant: "info",
        title: "Demo Mode — Read Only",
        description: "Sign in with Clerk to add contacts.",
      });
      setCreateOpen(false);
      return;
    }
    setSubmitting(true);
    try {
      await gtmflowApi.createContact(
        {
          first_name: firstName || undefined,
          last_name: lastName || undefined,
          email: email || undefined,
          title: title || undefined,
        },
        { token, organizationId }
      );
      setCreateOpen(false);
      setFirstName("");
      setLastName("");
      setEmail("");
      setTitle("");
      pushToast({ variant: "success", title: "Contact created" });
      await loadContacts();
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Unable to create contact",
        description: err instanceof ApiClientError ? err.message : "Request failed",
      });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleArchiveContact(c: ContactRow) {
    if (isDemo) {
      pushToast({
        variant: "info",
        title: "Demo Mode — Read Only",
        description: "Archiving contacts is disabled in public demo mode.",
      });
      return;
    }
    try {
      await gtmflowApi.archiveContact(c.id, { token, organizationId });
      setSelected(null);
      pushToast({ variant: "success", title: `Archived ${c.name}` });
      await loadContacts();
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Archive failed",
        description: err instanceof ApiClientError ? err.message : "Request failed",
      });
    }
  }

  const columns: TableColumn<ContactRow>[] = [
    {
      key: "name",
      header: "Contact",
      render: (r) => (
        <div>
          <p className="font-semibold text-[#1C1917]">{r.name}</p>
          <p className="text-xs text-[#78716C]">{r.email}</p>
        </div>
      ),
    },
    { key: "title", header: "Job Title", render: (r) => <span className="text-xs">{r.title}</span> },
    {
      key: "department",
      header: "Department",
      render: (r) => <StatusBadge variant="neutral" dot={false}>{r.department}</StatusBadge>,
    },
    { key: "seniority", header: "Seniority", render: (r) => <span className="text-xs">{r.seniority}</span> },
    {
      key: "companyName",
      header: "Associated Company",
      render: (r) => <span className="text-xs font-medium text-[#EA580C]">{r.companyName}</span>,
    },
    {
      key: "status",
      header: "Status",
      render: (r) => (
        <StatusBadge
          variant={r.status === "verified" ? "success" : r.status === "bounced" ? "error" : "warning"}
        >
          {r.status}
        </StatusBadge>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Contacts"
        description="Decision-makers normalized and linked to target accounts."
        badge={<StatusBadge variant="brand">{total} contacts</StatusBadge>}
        actions={
          <Button leftIcon={<Plus className="h-4 w-4" />} onClick={() => setCreateOpen(true)}>
            Add Contact
          </Button>
        }
      />

      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="w-full lg:w-80">
          <SearchField
            value={search}
            onValueChange={(v) => {
              setSearch(v);
              setPage(1);
            }}
            placeholder="Search name, email, title..."
          />
        </div>
        <div className="flex flex-wrap gap-2.5">
          <div className="w-40">
            <Dropdown
              value={department}
              onChange={(v) => {
                setDepartment(v);
                setPage(1);
              }}
              options={[
                { value: "all", label: "All Departments" },
                { value: "Revenue", label: "Revenue" },
                { value: "Executive", label: "Executive" },
                { value: "Operations", label: "Operations" },
                { value: "Engineering", label: "Engineering" },
                { value: "Marketing", label: "Marketing" },
              ]}
            />
          </div>
          <div className="w-36">
            <Dropdown
              value={seniority}
              onChange={(v) => {
                setSeniority(v);
                setPage(1);
              }}
              options={[
                { value: "all", label: "All Seniority" },
                { value: "C-Level", label: "C-Level" },
                { value: "VP", label: "VP" },
                { value: "Director", label: "Director" },
                { value: "Manager", label: "Manager" },
              ]}
            />
          </div>
        </div>
      </div>

      {loading ? (
        <SkeletonTable rows={5} />
      ) : error ? (
        <ErrorState title="Failed to load contacts" message={error} onRetry={loadContacts} />
      ) : (
        <DataTable
          columns={columns}
          data={rows}
          rowKey={(r) => r.id}
          onRowClick={setSelected}
          emptyState={
            <EmptyState
              icon={<Users className="h-6 w-6" />}
              title="No contacts found"
              description="Add a contact or adjust your search and filters."
              action={
                <Button variant="outline" onClick={() => setCreateOpen(true)}>
                  Add Contact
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

      <Drawer
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        title={selected?.name ?? ""}
        subtitle={selected ? `${selected.title} · ${selected.companyName}` : undefined}
        footer={
          selected && (
            <>
              <Button
                variant="danger"
                leftIcon={<Trash2 className="h-4 w-4" />}
                onClick={() => void handleArchiveContact(selected)}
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
          <div className="space-y-3 text-sm">
            <p className="text-[#78716C]">Email: {selected.email}</p>
            <p className="text-[#78716C]">Department: {selected.department}</p>
            <p className="text-[#78716C]">Seniority: {selected.seniority}</p>
          </div>
        )}
      </Drawer>

      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Add Contact"
        description="Emails and phone numbers are validated and normalized on save."
        footer={
          <>
            <Button variant="outline" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button loading={submitting} onClick={() => void handleCreateContact()}>
              Save Contact
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <Input label="First Name" value={firstName} onChange={(e) => setFirstName(e.target.value)} />
          <Input label="Last Name" value={lastName} onChange={(e) => setLastName(e.target.value)} />
          <Input label="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          <Input label="Job Title" value={title} onChange={(e) => setTitle(e.target.value)} />
        </div>
      </Modal>
    </div>
  );
}
