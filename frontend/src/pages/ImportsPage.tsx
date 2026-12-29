import { useCallback, useEffect, useRef, useState } from "react";
import { Download, FileSpreadsheet, RefreshCw, Upload } from "lucide-react";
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
  PageHeader,
  SkeletonTable,
  StatusBadge,
  useToast,
  type TableColumn,
} from "@/components/ui";
import { useAuthSession } from "@/app/AuthSessionContext";
import { DEMO_CSV_PREVIEW_ROWS, DEMO_IMPORT_BATCHES } from "@/data/demo/pagesDemoData";
import { ApiClientError } from "@/services/apiClient";
import {
  gtmflowApi,
  type ImportBatchDto,
  type ImportUploadDto,
} from "@/services/gtmflowApi";

const MAPPABLE_FIELDS = [
  { value: "", label: "— Ignore Column —" },
  { value: "company_name", label: "Company Name" },
  { value: "domain", label: "Website / Domain" },
  { value: "website_url", label: "Website URL" },
  { value: "industry", label: "Industry" },
  { value: "employee_count", label: "Employee Count" },
  { value: "hq_country", label: "HQ Country" },
  { value: "contact_first_name", label: "Contact First Name" },
  { value: "contact_last_name", label: "Contact Last Name" },
  { value: "contact_email", label: "Contact Email" },
  { value: "contact_title", label: "Contact Title" },
  { value: "contact_department", label: "Contact Department" },
  { value: "contact_seniority", label: "Contact Seniority" },
  { value: "contact_phone", label: "Contact Phone" },
];

export function ImportsPage() {
  const { pushToast } = useToast();
  const { token, organizationId, isDemo } = useAuthSession();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [batches, setBatches] = useState<ImportBatchDto[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [uploadPreview, setUploadPreview] = useState<ImportUploadDto | null>(null);
  const [mappings, setMappings] = useState<Record<string, string>>({
    company_name: "company_name",
    domain: "domain",
    industry: "industry",
    employees: "employee_count",
    country: "hq_country",
    contact_email: "contact_email",
  });
  const [importType, setImportType] = useState<"accounts" | "contacts" | "combined">("combined");
  const [dupStrategy, setDupStrategy] = useState<"skip" | "update" | "flag">("skip");
  const [submitting, setSubmitting] = useState(false);

  const loadBatches = useCallback(async () => {
    if (isDemo) {
      setBatches(
        DEMO_IMPORT_BATCHES.map((b) => ({
          id: b.id,
          filename: b.filename,
          status: b.status,
          import_type: "combined",
          duplicate_strategy: "skip",
          total_rows: b.totalRows,
          processed_rows: b.totalRows,
          valid_rows: b.validRows,
          duplicate_rows: b.duplicateRows,
          error_rows: b.errorRows,
          progress: b.progress,
          job_id: null,
          created_at: b.createdAt,
          completed_at: null,
        }))
      );
      setError(null);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const resp = await gtmflowApi.listImports({ page: 1, page_size: 20 }, { token, organizationId });
      setBatches(resp.items);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load import batches.");
      setBatches([]);
    } finally {
      setLoading(false);
    }
  }, [isDemo, token, organizationId]);

  useEffect(() => {
    void loadBatches();
  }, [loadBatches]);

  async function handleFileSelect(file: File | undefined) {
    if (!file) return;
    if (isDemo) {
      pushToast({
        variant: "info",
        title: "Demo Mode — Read Only",
        description: "Live CSV uploads require an authenticated Clerk workspace.",
      });
      return;
    }
    setSubmitting(true);
    try {
      const resp = await gtmflowApi.uploadImportCsv(file, { token, organizationId });
      setUploadPreview(resp);
      setMappings(resp.suggested_mapping);
      pushToast({
        variant: "success",
        title: `Uploaded ${resp.filename}`,
        description: `${resp.total_rows} rows detected. Confirm column mapping to start import.`,
      });
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Upload failed",
        description: err instanceof ApiClientError ? err.message : "Invalid CSV upload",
      });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleConfirmImport() {
    if (!uploadPreview) return;
    setSubmitting(true);
    try {
      await gtmflowApi.confirmImportBatch(
        uploadPreview.batch_id,
        {
          import_type: importType,
          column_mapping: mappings,
          duplicate_strategy: dupStrategy,
        },
        { token, organizationId }
      );
      setUploadPreview(null);
      pushToast({
        variant: "success",
        title: "Import queued",
        description: "Celery worker is processing rows asynchronously.",
      });
      await loadBatches();
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Confirm failed",
        description: err instanceof ApiClientError ? err.message : "Unable to start import",
      });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDownloadErrors(batch: ImportBatchDto) {
    if (isDemo) {
      const csv = "row_number,error_message,raw_data\n14,Invalid domain,not-a-domain\n";
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${batch.id}_errors.csv`;
      a.click();
      URL.revokeObjectURL(url);
      return;
    }
    try {
      const csvText = await gtmflowApi.downloadImportErrorsCsv(batch.id, { token, organizationId });
      const blob = new Blob([csvText], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${batch.id}_errors.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Download failed",
        description: err instanceof ApiClientError ? err.message : "Unable to fetch errors",
      });
    }
  }

  async function handleRetry(batch: ImportBatchDto) {
    if (isDemo) return;
    try {
      await gtmflowApi.retryImportBatch(batch.id, { token, organizationId });
      pushToast({ variant: "info", title: `Retrying ${batch.filename}` });
      await loadBatches();
    } catch (err) {
      pushToast({
        variant: "error",
        title: "Retry failed",
        description: err instanceof ApiClientError ? err.message : "Unable to retry",
      });
    }
  }

  const batchColumns: TableColumn<ImportBatchDto>[] = [
    {
      key: "filename",
      header: "File",
      render: (r) => (
        <div>
          <p className="font-semibold text-[#1C1917]">{r.filename}</p>
          <p className="text-xs text-[#78716C]">{r.created_at}</p>
        </div>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (r) => (
        <StatusBadge
          variant={
            r.status === "completed"
              ? "success"
              : r.status === "processing" || r.status === "mapped"
                ? "brand"
                : r.status === "failed"
                  ? "error"
                  : "neutral"
          }
        >
          {r.status}
        </StatusBadge>
      ),
    },
    {
      key: "validation",
      header: "Results",
      render: (r) => (
        <span className="text-xs text-[#1C1917]">
          {r.valid_rows} imported ·{" "}
          <span className="text-[#D97706]">{r.duplicate_rows} dupes</span> ·{" "}
          <span className="text-[#DC2626]">{r.error_rows} errors</span>
        </span>
      ),
    },
    {
      key: "progress",
      header: "Progress",
      render: (r) => (
        <div className="flex items-center gap-2">
          <div className="h-2 w-24 overflow-hidden rounded-full bg-[#F5F5F4]">
            <div style={{ width: `${r.progress}%` }} className="h-full bg-[#F97316]" />
          </div>
          <span className="text-xs font-medium">{r.progress}%</span>
        </div>
      ),
    },
    {
      key: "actions",
      header: "Actions",
      align: "right",
      render: (r) => (
        <div className="flex justify-end gap-2">
          {r.error_rows > 0 && (
            <Button
              size="sm"
              variant="outline"
              leftIcon={<Download className="h-3.5 w-3.5" />}
              onClick={() => void handleDownloadErrors(r)}
            >
              Errors CSV
            </Button>
          )}
          {r.status === "failed" && !isDemo && (
            <Button
              size="sm"
              variant="outline"
              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
              onClick={() => void handleRetry(r)}
            >
              Retry
            </Button>
          )}
        </div>
      ),
    },
  ];

  const previewRows = uploadPreview ? uploadPreview.preview_rows : isDemo ? DEMO_CSV_PREVIEW_ROWS : [];
  const previewHeaders = uploadPreview
    ? uploadPreview.headers
    : isDemo
      ? Object.keys(DEMO_CSV_PREVIEW_ROWS[0])
      : [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Imports"
        description="Upload CSV prospect lists, map columns, choose duplicate handling, and track Celery import batches."
        actions={
          <>
            <input
              ref={fileInputRef}
              type="file"
              accept=".csv"
              className="hidden"
              onChange={(e) => void handleFileSelect(e.target.files?.[0])}
            />
            <Button
              loading={submitting}
              leftIcon={<Upload className="h-4 w-4" />}
              onClick={() => fileInputRef.current?.click()}
            >
              Upload CSV
            </Button>
          </>
        }
      />

      {(uploadPreview || isDemo) && (
        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="lg:col-span-5">
            <CardHeader>
              <div>
                <CardTitle>Column Mapping &amp; Strategy</CardTitle>
                <CardDescription>
                  {uploadPreview
                    ? `${uploadPreview.filename} (${uploadPreview.total_rows} rows)`
                    : "Sample column mapping preview (Demo Mode)"}
                </CardDescription>
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-2 gap-3">
                <Dropdown
                  label="Import Type"
                  value={importType}
                  onChange={(v) => setImportType(v as "accounts" | "contacts" | "combined")}
                  options={[
                    { value: "combined", label: "Combined" },
                    { value: "accounts", label: "Accounts Only" },
                    { value: "contacts", label: "Contacts Only" },
                  ]}
                />
                <Dropdown
                  label="Duplicate Handling"
                  value={dupStrategy}
                  onChange={(v) => setDupStrategy(v as "skip" | "update" | "flag")}
                  options={[
                    { value: "skip", label: "Skip Duplicates" },
                    { value: "update", label: "Update Existing" },
                    { value: "flag", label: "Flag for Review" },
                  ]}
                />
              </div>

              <div className="space-y-2.5">
                {previewHeaders.map((srcCol) => (
                  <div key={srcCol} className="grid grid-cols-2 items-center gap-3">
                    <span className="truncate rounded-lg border border-[#E7E5E4] bg-[#FFF7ED]/60 px-3 py-2 font-mono text-xs text-[#1C1917]">
                      {srcCol}
                    </span>
                    <Dropdown
                      value={mappings[srcCol] ?? ""}
                      onChange={(val) => setMappings((prev) => ({ ...prev, [srcCol]: val }))}
                      options={MAPPABLE_FIELDS}
                    />
                  </div>
                ))}
              </div>

              {uploadPreview && (
                <Button
                  className="w-full"
                  loading={submitting}
                  onClick={() => void handleConfirmImport()}
                >
                  Confirm &amp; Start Import
                </Button>
              )}
            </CardContent>
          </Card>

          <Card className="lg:col-span-7">
            <CardHeader>
              <div>
                <CardTitle>Data Preview</CardTitle>
                <CardDescription>First rows detected from CSV</CardDescription>
              </div>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto rounded-xl border border-[#E7E5E4]">
                <table className="w-full text-left text-xs">
                  <thead className="bg-[#FFF7ED]/70 text-[#78716C]">
                    <tr>
                      {previewHeaders.map((h) => (
                        <th key={h} className="px-3 py-2.5">
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E7E5E4]">
                    {previewRows.map((row, idx) => (
                      <tr key={idx}>
                        {previewHeaders.map((h) => (
                          <td key={h} className="px-3 py-2.5">
                            {(row as Record<string, string>)[h] || "—"}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      <div className="space-y-3">
        <div className="flex items-center gap-2">
          <FileSpreadsheet className="h-4 w-4 text-[#F97316]" />
          <h2 className="font-heading text-lg font-bold text-[#1C1917]">Import Batch History</h2>
        </div>
        {loading ? (
          <SkeletonTable rows={4} />
        ) : error ? (
          <ErrorState title="Failed to load import batches" message={error} onRetry={loadBatches} />
        ) : (
          <DataTable
            columns={batchColumns}
            data={batches}
            rowKey={(r) => r.id}
            emptyState={
              <EmptyState
                icon={<FileSpreadsheet className="h-6 w-6" />}
                title="No CSV imports yet"
                description="Upload a .csv file to map columns and import accounts or contacts."
                action={
                  <Button variant="outline" onClick={() => fileInputRef.current?.click()}>
                    Upload First CSV
                  </Button>
                }
              />
            }
          />
        )}
      </div>
    </div>
  );
}
