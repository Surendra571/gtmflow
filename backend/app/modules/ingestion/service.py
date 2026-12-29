import csv
import hashlib
import io
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.models import (
    Account,
    AccountContact,
    BackgroundJob,
    Contact,
    DeduplicationMatch,
    ImportBatch,
    ImportRow,
)
from app.modules.audit.activity import record_activity_event
from app.modules.ingestion.storage import ImportStorageAdapter
from app.modules.normalization.utils import (
    normalize_company_name,
    normalize_domain,
    normalize_phone,
    validate_and_normalize_email,
    validate_website_url,
)

HEADER_ALIASES: dict[str, str] = {
    "company": "company_name",
    "company_name": "company_name",
    "account_name": "company_name",
    "name": "company_name",
    "domain": "domain",
    "website": "website_url",
    "website_url": "website_url",
    "url": "website_url",
    "industry": "industry",
    "employees": "employee_count",
    "employee_count": "employee_count",
    "country": "hq_country",
    "hq_country": "hq_country",
    "city": "hq_city",
    "hq_city": "hq_city",
    "first_name": "contact_first_name",
    "contact_first_name": "contact_first_name",
    "last_name": "contact_last_name",
    "contact_last_name": "contact_last_name",
    "email": "contact_email",
    "contact_email": "contact_email",
    "title": "contact_title",
    "job_title": "contact_title",
    "contact_title": "contact_title",
    "department": "contact_department",
    "contact_department": "contact_department",
    "seniority": "contact_seniority",
    "contact_seniority": "contact_seniority",
    "phone": "contact_phone",
    "contact_phone": "contact_phone",
}


def compute_file_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def parse_csv_preview(content: bytes) -> tuple[list[str], list[dict[str, str]], int]:
    """Decode CSV bytes and return (headers, first 5 rows, total data row count)."""
    try:
        text_data = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV file must be UTF-8 encoded.") from exc

    reader = csv.DictReader(io.StringIO(text_data))
    if not reader.fieldnames:
        raise ValueError("CSV file has no header row.")

    headers = [h.strip() for h in reader.fieldnames if h and h.strip()]
    if not headers:
        raise ValueError("CSV file headers cannot be empty.")

    preview: list[dict[str, str]] = []
    total = 0
    for row in reader:
        total += 1
        if len(preview) < 5:
            preview.append({h: (row.get(h) or "").strip() for h in headers})

    if total == 0:
        raise ValueError("CSV file contains no data rows.")

    return headers, preview, total


def suggest_column_mapping(headers: list[str]) -> dict[str, str]:
    """Suggest GTMFlow target fields from CSV header names."""
    mapping: dict[str, str] = {}
    for h in headers:
        key = h.strip().lower().replace(" ", "_")
        if key in HEADER_ALIASES:
            mapping[h] = HEADER_ALIASES[key]
    return mapping


def _extract_mapped_row(raw_row: dict[str, str], column_mapping: dict[str, str]) -> dict[str, str]:
    mapped: dict[str, str] = {}
    for src_col, target_field in column_mapping.items():
        if target_field and src_col in raw_row:
            val = (raw_row.get(src_col) or "").strip()
            if val:
                mapped[target_field] = val
    return mapped


def process_import_batch_sync(
    db: Session,
    batch_id: uuid.UUID,
    storage: ImportStorageAdapter | None = None,
) -> ImportBatch:
    """Idempotently process an ImportBatch row-by-row with partial success and error reporting."""
    batch = db.scalar(select(ImportBatch).where(ImportBatch.id == batch_id))
    if batch is None:
        raise ValueError(f"ImportBatch {batch_id} not found.")

    job = db.scalar(
        select(BackgroundJob).where(
            BackgroundJob.target_type == "import_batch",
            BackgroundJob.target_id == batch.id,
        )
    )

    config = batch.column_mapping_json or {}
    column_mapping: dict[str, str] = config.get("mapping", {})
    import_type: str = config.get("import_type", "combined")
    duplicate_strategy: str = config.get("duplicate_strategy", "skip")

    adapter = storage or ImportStorageAdapter(get_settings())
    batch.status = "processing"
    if job:
        job.status = "running"
        job.started_at = datetime.now(UTC)
    db.commit()

    try:
        raw_bytes = adapter.get_bytes(batch.r2_object_key)
        text_data = raw_bytes.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text_data))

        existing_row_nums = set(
            db.scalars(
                select(ImportRow.row_number).where(
                    ImportRow.import_batch_id == batch.id,
                    ImportRow.status.in_(["imported", "duplicate"]),
                )
            ).all()
        )

        error_reasons: dict[str, int] = {}
        chunk_count = 0

        for idx, raw_row in enumerate(reader, start=1):
            if idx in existing_row_nums:
                continue

            clean_raw = {k: (v or "").strip() for k, v in raw_row.items() if k is not None}
            mapped = _extract_mapped_row(clean_raw, column_mapping)

            existing_err_row = db.scalar(
                select(ImportRow).where(
                    ImportRow.import_batch_id == batch.id,
                    ImportRow.row_number == idx,
                )
            )

            try:
                account_id: uuid.UUID | None = None
                contact_id: uuid.UUID | None = None
                is_duplicate = False

                if import_type in {"accounts", "combined"}:
                    comp_name = mapped.get("company_name")
                    if not comp_name:
                        raise ValueError("Missing required company_name.")

                    norm_domain = normalize_domain(mapped.get("domain"))
                    website_url = validate_website_url(mapped.get("website_url"))
                    emp_count: int | None = None
                    if mapped.get("employee_count"):
                        try:
                            emp_count = int(mapped["employee_count"])
                            if emp_count <= 0:
                                raise ValueError("employee_count must be positive.")
                        except ValueError as exc:
                            raise ValueError(
                                f"Invalid employee_count '{mapped['employee_count']}'."
                            ) from exc

                    existing_acc = None
                    if norm_domain:
                        existing_acc = db.scalar(
                            select(Account).where(
                                Account.organization_id == batch.organization_id,
                                Account.normalized_domain == norm_domain,
                                Account.deleted_at.is_(None),
                            )
                        )

                    if existing_acc is not None:
                        is_duplicate = True
                        account_id = existing_acc.id
                        if duplicate_strategy == "update":
                            if mapped.get("industry"):
                                existing_acc.industry = mapped["industry"]
                            if mapped.get("hq_country"):
                                existing_acc.hq_country = mapped["hq_country"]
                            if emp_count is not None:
                                existing_acc.employee_count = emp_count
                        elif duplicate_strategy == "flag":
                            db.add(
                                DeduplicationMatch(
                                    organization_id=batch.organization_id,
                                    source_account_id=existing_acc.id,
                                    matched_account_id=existing_acc.id,
                                    match_type="exact_domain",
                                    confidence=1.0,
                                    status="pending",
                                )
                            )
                    else:
                        new_acc = Account(
                            organization_id=batch.organization_id,
                            import_batch_id=batch.id,
                            name=comp_name,
                            normalized_name=normalize_company_name(comp_name),
                            domain=norm_domain,
                            normalized_domain=norm_domain,
                            website_url=website_url,
                            industry=mapped.get("industry"),
                            employee_count=emp_count,
                            hq_country=mapped.get("hq_country"),
                            hq_city=mapped.get("hq_city"),
                        )
                        db.add(new_acc)
                        db.flush()
                        account_id = new_acc.id

                if import_type in {"contacts", "combined"} and (
                    import_type == "contacts" or mapped.get("contact_email")
                ):
                    norm_email = validate_and_normalize_email(mapped.get("contact_email"))
                    if import_type == "contacts" and not norm_email:
                        raise ValueError("Missing required contact_email.")

                    phone = normalize_phone(mapped.get("contact_phone"))
                    existing_cnt = None
                    if norm_email:
                        existing_cnt = db.scalar(
                            select(Contact).where(
                                Contact.organization_id == batch.organization_id,
                                Contact.normalized_email == norm_email,
                                Contact.deleted_at.is_(None),
                            )
                        )

                    if existing_cnt is not None:
                        is_duplicate = True
                        contact_id = existing_cnt.id
                        if duplicate_strategy == "update":
                            if mapped.get("contact_title"):
                                existing_cnt.title = mapped["contact_title"]
                            if mapped.get("contact_department"):
                                existing_cnt.department = mapped["contact_department"]
                            if mapped.get("contact_seniority"):
                                existing_cnt.seniority = mapped["contact_seniority"]
                    else:
                        new_cnt = Contact(
                            organization_id=batch.organization_id,
                            import_batch_id=batch.id,
                            first_name=mapped.get("contact_first_name"),
                            last_name=mapped.get("contact_last_name"),
                            email=norm_email,
                            normalized_email=norm_email,
                            title=mapped.get("contact_title"),
                            department=mapped.get("contact_department"),
                            seniority=mapped.get("contact_seniority"),
                            phone=phone,
                            contact_status="verified" if norm_email else "pending_enrichment",
                        )
                        db.add(new_cnt)
                        db.flush()
                        contact_id = new_cnt.id

                    if account_id is not None and contact_id is not None:
                        existing_link = db.scalar(
                            select(AccountContact).where(
                                AccountContact.organization_id == batch.organization_id,
                                AccountContact.account_id == account_id,
                                AccountContact.contact_id == contact_id,
                            )
                        )
                        if existing_link is None:
                            db.add(
                                AccountContact(
                                    organization_id=batch.organization_id,
                                    account_id=account_id,
                                    contact_id=contact_id,
                                    is_primary=True,
                                )
                            )

                row_status = "duplicate" if is_duplicate else "imported"
                if existing_err_row is not None:
                    existing_err_row.status = row_status
                    existing_err_row.error_message = None
                    existing_err_row.normalized_data_json = mapped
                    existing_err_row.account_id = account_id
                    existing_err_row.contact_id = contact_id
                else:
                    db.add(
                        ImportRow(
                            organization_id=batch.organization_id,
                            import_batch_id=batch.id,
                            row_number=idx,
                            raw_data_json=clean_raw,
                            normalized_data_json=mapped,
                            status=row_status,
                            account_id=account_id,
                            contact_id=contact_id,
                        )
                    )

                if is_duplicate:
                    batch.duplicate_rows += 1
                else:
                    batch.valid_rows += 1

            except ValueError as row_err:
                reason = str(row_err)
                error_reasons[reason] = error_reasons.get(reason, 0) + 1
                if existing_err_row is not None:
                    existing_err_row.status = "error"
                    existing_err_row.error_message = reason
                else:
                    db.add(
                        ImportRow(
                            organization_id=batch.organization_id,
                            import_batch_id=batch.id,
                            row_number=idx,
                            raw_data_json=clean_raw,
                            normalized_data_json=mapped,
                            status="error",
                            error_message=reason,
                        )
                    )
                batch.error_rows += 1

            batch.processed_rows += 1
            chunk_count += 1
            if chunk_count >= 100:
                if job and batch.total_rows > 0:
                    job.progress = min(99, int((batch.processed_rows / batch.total_rows) * 100))
                db.commit()
                chunk_count = 0

        batch.status = "completed"
        batch.completed_at = datetime.now(UTC)
        batch.error_summary_json = {"reasons": error_reasons} if error_reasons else None
        if job:
            job.status = "completed"
            job.progress = 100
            job.finished_at = datetime.now(UTC)
        record_activity_event(
            db,
            organization_id=batch.organization_id,
            event_type="import_completed",
            title="Import completed",
            description=(
                f"Processed '{batch.filename}': {batch.valid_rows} imported, "
                f"{batch.duplicate_rows} duplicates, {batch.error_rows} errors."
            ),
            status="success" if batch.error_rows == 0 else "warning",
            actor_type="worker",
            job_id=job.id if job else None,
            metadata={
                "batch_id": str(batch.id),
                "valid_rows": batch.valid_rows,
                "duplicate_rows": batch.duplicate_rows,
                "error_rows": batch.error_rows,
            },
        )
        db.commit()
        return batch

    except Exception as exc:
        db.rollback()
        failed_batch = db.scalar(select(ImportBatch).where(ImportBatch.id == batch_id))
        if failed_batch:
            failed_batch.status = "failed"
            failed_batch.error_summary_json = {"fatal_error": str(exc)}
        failed_job = db.scalar(
            select(BackgroundJob).where(
                BackgroundJob.target_type == "import_batch",
                BackgroundJob.target_id == batch_id,
            )
        )
        if failed_job:
            failed_job.status = "failed"
            failed_job.error_message = str(exc)
            failed_job.finished_at = datetime.now(UTC)
        db.commit()
        raise
