import csv
import io
import math
import re
import uuid

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.database.models import BackgroundJob, ImportBatch, ImportRow
from app.database.session import get_db
from app.modules.audit.activity import record_activity_event
from app.modules.auth.context import AuthContext
from app.modules.auth.dependencies import (
    get_auth_context,
    require_permission,
    require_writable_org,
)
from app.modules.auth.permissions import Permission
from app.modules.ingestion.schemas import (
    ImportBatchDetailResponse,
    ImportBatchSummary,
    ImportConfirmRequest,
    ImportRowErrorItem,
    ImportUploadResponse,
    PaginatedImportBatchesResponse,
)
from app.modules.ingestion.service import (
    compute_file_hash,
    parse_csv_preview,
    suggest_column_mapping,
)
from app.modules.ingestion.storage import ImportStorageAdapter
from app.modules.ingestion.tasks import process_import_batch_task

router = APIRouter(prefix="/imports", tags=["imports"])


def get_import_storage() -> ImportStorageAdapter:
    return ImportStorageAdapter(get_settings())


def _safe_filename(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]", "_", name)[:120] or "upload.csv"


def _to_summary(batch: ImportBatch, job: BackgroundJob | None = None) -> ImportBatchSummary:
    cfg = batch.column_mapping_json or {}
    progress = 100 if batch.status == "completed" else 0
    if batch.total_rows > 0 and batch.status == "processing":
        progress = min(99, int((batch.processed_rows / batch.total_rows) * 100))
    if job is not None and batch.status != "completed":
        progress = job.progress

    return ImportBatchSummary(
        id=str(batch.id),
        filename=batch.filename,
        status=batch.status,
        import_type=cfg.get("import_type"),
        duplicate_strategy=cfg.get("duplicate_strategy"),
        total_rows=batch.total_rows,
        processed_rows=batch.processed_rows,
        valid_rows=batch.valid_rows,
        duplicate_rows=batch.duplicate_rows,
        error_rows=batch.error_rows,
        progress=progress,
        job_id=str(job.id) if job else None,
        error_summary=batch.error_summary_json,
        created_at=batch.created_at,
        completed_at=batch.completed_at,
    )


@router.post("/upload", response_model=ImportUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_csv(
    file: UploadFile = File(...),
    force: bool = Query(default=False),
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.IMPORTS_CREATE)),
    db: Session = Depends(get_db),
    storage: ImportStorageAdapter = Depends(get_import_storage),
) -> ImportUploadResponse:
    """Upload and validate a CSV file, store in R2/staging, and return headers + preview."""
    filename = file.filename or "upload.csv"
    if not filename.lower().endswith(".csv"):
        raise AppError(
            code="INVALID_FILE_TYPE",
            message="Only .csv files are supported.",
            status_code=400,
        )

    settings = get_settings()
    content = await file.read()
    if len(content) == 0:
        raise AppError(code="EMPTY_FILE", message="Uploaded CSV file is empty.", status_code=400)
    if len(content) > settings.max_import_file_bytes:
        raise AppError(
            code="FILE_TOO_LARGE",
            message=f"File exceeds maximum size of {settings.max_import_file_bytes} bytes.",
            status_code=413,
        )

    try:
        headers, preview_rows, total_rows = parse_csv_preview(content)
    except ValueError as exc:
        raise AppError(code="INVALID_CSV", message=str(exc), status_code=400) from exc

    file_hash = compute_file_hash(content)
    if not force:
        existing_batches = db.scalars(
            select(ImportBatch).where(
                ImportBatch.organization_id == ctx.organization.id,
                ImportBatch.status.in_(["uploaded", "processing", "completed"]),
            )
        ).all()
        for b in existing_batches:
            if (b.column_mapping_json or {}).get("file_hash") == file_hash:
                raise AppError(
                    code="DUPLICATE_UPLOAD",
                    message="This exact CSV file has already been uploaded for your organization.",
                    status_code=409,
                )

    batch_id = uuid.uuid4()
    safe_name = _safe_filename(filename)
    object_key = f"{ctx.organization.id}/imports/{batch_id}/{safe_name}"
    r2_stored = storage.put_bytes(object_key, content)

    batch = ImportBatch(
        id=batch_id,
        organization_id=ctx.organization.id,
        uploaded_by_user_id=ctx.user_profile.id if ctx.user_profile else None,
        filename=safe_name,
        r2_object_key=object_key,
        status="uploaded",
        total_rows=total_rows,
        column_mapping_json={"file_hash": file_hash, "headers": headers},
    )
    db.add(batch)
    db.commit()

    return ImportUploadResponse(
        batch_id=str(batch.id),
        filename=safe_name,
        total_rows=total_rows,
        headers=headers,
        preview_rows=preview_rows,
        suggested_mapping=suggest_column_mapping(headers),
        r2_stored=r2_stored,
    )


@router.post("/{batch_id}/confirm", response_model=ImportBatchSummary)
def confirm_import(
    batch_id: uuid.UUID,
    payload: ImportConfirmRequest,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.IMPORTS_CREATE)),
    db: Session = Depends(get_db),
) -> ImportBatchSummary:
    """Confirm column mapping and duplicate handling, and enqueue Celery import job."""
    batch = db.scalar(
        select(ImportBatch).where(
            ImportBatch.id == batch_id,
            ImportBatch.organization_id == ctx.organization.id,
        )
    )
    if batch is None:
        raise AppError(code="IMPORT_NOT_FOUND", message="Import batch not found.", status_code=404)

    existing_job = db.scalar(
        select(BackgroundJob).where(
            BackgroundJob.target_type == "import_batch",
            BackgroundJob.target_id == batch.id,
        )
    )

    # Idempotent confirm: do not re-enqueue if already queued/processing/completed
    if batch.status in {"mapped", "processing", "completed"}:
        return _to_summary(batch, existing_job)

    mapped_targets = set(payload.column_mapping.values())
    if payload.import_type in {"accounts", "combined"} and "company_name" not in mapped_targets:
        raise AppError(
            code="MISSING_REQUIRED_MAPPING",
            message="Column mapping must include 'company_name'.",
            status_code=422,
        )
    if payload.import_type == "contacts" and "contact_email" not in mapped_targets:
        raise AppError(
            code="MISSING_REQUIRED_MAPPING",
            message="Column mapping for contacts must include 'contact_email'.",
            status_code=422,
        )

    existing_meta = dict(batch.column_mapping_json or {})
    existing_meta.update(
        {
            "mapping": payload.column_mapping,
            "import_type": payload.import_type,
            "duplicate_strategy": payload.duplicate_strategy,
        }
    )
    batch.column_mapping_json = existing_meta
    batch.status = "mapped"

    task_result = process_import_batch_task.delay(str(batch.id))
    job = BackgroundJob(
        organization_id=ctx.organization.id,
        celery_task_id=str(task_result.id),
        job_type="import_parse",
        target_type="import_batch",
        target_id=batch.id,
        status="queued",
        progress=0,
    )
    db.add(job)
    db.flush()
    record_activity_event(
        db,
        organization_id=ctx.organization.id,
        event_type="import_started",
        title="Import started",
        description=f"Queued CSV import batch '{batch.filename}' ({batch.total_rows} rows).",
        status="running",
        actor_type="user",
        actor_id=ctx.user_profile.id if ctx.user_profile else None,
        job_id=job.id,
        metadata={"batch_id": str(batch.id), "filename": batch.filename},
    )
    db.commit()
    db.refresh(batch)
    return _to_summary(batch, job)


@router.get("", response_model=PaginatedImportBatchesResponse)
def list_imports(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> PaginatedImportBatchesResponse:
    """List tenant-scoped import batches."""
    filters = [ImportBatch.organization_id == ctx.organization.id]
    total = db.scalar(select(func.count()).select_from(ImportBatch).where(*filters)) or 0
    batches = list(
        db.scalars(
            select(ImportBatch)
            .where(*filters)
            .order_by(desc(ImportBatch.created_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return PaginatedImportBatchesResponse(
        items=[_to_summary(b) for b in batches],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/{batch_id}", response_model=ImportBatchDetailResponse)
def get_import_detail(
    batch_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ImportBatchDetailResponse:
    """Get import batch progress, summary, and sample error rows."""
    batch = db.scalar(
        select(ImportBatch).where(
            ImportBatch.id == batch_id,
            ImportBatch.organization_id == ctx.organization.id,
        )
    )
    if batch is None:
        raise AppError(code="IMPORT_NOT_FOUND", message="Import batch not found.", status_code=404)

    job = db.scalar(
        select(BackgroundJob).where(
            BackgroundJob.target_type == "import_batch",
            BackgroundJob.target_id == batch.id,
        )
    )
    err_rows = list(
        db.scalars(
            select(ImportRow)
            .where(
                ImportRow.import_batch_id == batch.id,
                ImportRow.organization_id == ctx.organization.id,
                ImportRow.status == "error",
            )
            .order_by(ImportRow.row_number.asc())
            .limit(20)
        ).all()
    )
    summary = _to_summary(batch, job)
    return ImportBatchDetailResponse(
        **summary.model_dump(),
        sample_errors=[
            ImportRowErrorItem(
                row_number=r.row_number,
                error_message=r.error_message or "Validation error",
                raw_data=r.raw_data_json,
            )
            for r in err_rows
        ],
    )


@router.get("/{batch_id}/errors")
def download_import_errors(
    batch_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Download row-level validation errors as a CSV report."""
    batch = db.scalar(
        select(ImportBatch).where(
            ImportBatch.id == batch_id,
            ImportBatch.organization_id == ctx.organization.id,
        )
    )
    if batch is None:
        raise AppError(code="IMPORT_NOT_FOUND", message="Import batch not found.", status_code=404)

    err_rows = list(
        db.scalars(
            select(ImportRow)
            .where(
                ImportRow.import_batch_id == batch.id,
                ImportRow.organization_id == ctx.organization.id,
                ImportRow.status == "error",
            )
            .order_by(ImportRow.row_number.asc())
        ).all()
    )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["row_number", "error_message", "raw_data"])
    for r in err_rows:
        writer.writerow([r.row_number, r.error_message or "", str(r.raw_data_json)])
    buf.seek(0)

    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{batch.id}_errors.csv"'},
    )


@router.post("/{batch_id}/retry", response_model=ImportBatchSummary)
def retry_failed_import(
    batch_id: uuid.UUID,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.IMPORTS_CREATE)),
    db: Session = Depends(get_db),
) -> ImportBatchSummary:
    """Safely retry a failed import batch (skips rows already imported)."""
    batch = db.scalar(
        select(ImportBatch).where(
            ImportBatch.id == batch_id,
            ImportBatch.organization_id == ctx.organization.id,
        )
    )
    if batch is None:
        raise AppError(code="IMPORT_NOT_FOUND", message="Import batch not found.", status_code=404)
    if batch.status != "failed":
        raise AppError(
            code="RETRY_NOT_ALLOWED",
            message="Only failed import batches can be retried.",
            status_code=409,
        )

    batch.status = "mapped"
    task_result = process_import_batch_task.delay(str(batch.id))
    job = db.scalar(
        select(BackgroundJob).where(
            BackgroundJob.target_type == "import_batch",
            BackgroundJob.target_id == batch.id,
        )
    )
    if job:
        job.celery_task_id = str(task_result.id)
        job.status = "queued"
        job.error_message = None
    db.commit()
    db.refresh(batch)
    return _to_summary(batch, job)
