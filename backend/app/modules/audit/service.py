"""Immutable audit log recording, querying, and operational monitoring service."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.database.models import (
    AiAgentRun,
    AuditLog,
    CrmSyncLog,
    ImportBatch,
    UserProfile,
    WebhookEvent,
)
from app.database.session import check_database_connection
from app.modules.audit.redaction import redact_sensitive_data
from app.modules.jobs.service import check_worker_health


def record_audit_log(
    db: Session,
    *,
    organization_id: uuid.UUID,
    action: str,
    resource_type: str,
    resource_id: uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
    actor_type: str = "user",
    metadata: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    """Append an immutable, redacted AuditLog entry."""
    safe_meta = redact_sensitive_data(metadata) if metadata is not None else None
    entry = AuditLog(
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        actor_type=actor_type,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        metadata_json=safe_meta,
        ip_address=ip_address,
    )
    db.add(entry)
    return entry


def list_audit_logs_for_org(
    db: Session,
    organization_id: uuid.UUID,
    *,
    category: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[tuple[AuditLog, str | None]], int]:
    """Return tenant-scoped audit logs with optional category and search filters."""
    stmt = (
        select(AuditLog, UserProfile.email)
        .outerjoin(UserProfile, AuditLog.actor_user_id == UserProfile.id)
        .where(AuditLog.organization_id == organization_id)
    )
    count_stmt = select(func.count(AuditLog.id)).where(AuditLog.organization_id == organization_id)

    if category and category != "all":
        prefix_map = {
            "user": ("user.", "organization.", "role.", "member."),
            "record": ("account.", "contact.", "import.", "deduplication.", "scoring.", "icp."),
            "approval": ("approval.",),
            "integration": ("crm.", "integration.", "webhook.", "job."),
        }
        prefixes = prefix_map.get(category)
        if prefixes:
            conds = [AuditLog.action.startswith(p) for p in prefixes]
            stmt = stmt.where(or_(*conds))
            count_stmt = count_stmt.where(or_(*conds))

    if search:
        pattern = f"%{search.strip()}%"
        cond = or_(
            AuditLog.action.ilike(pattern),
            AuditLog.resource_type.ilike(pattern),
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = int(db.scalar(count_stmt) or 0)
    rows = list(
        db.execute(
            stmt.order_by(desc(AuditLog.created_at)).offset((page - 1) * page_size).limit(page_size)
        ).all()
    )
    return [(row[0], row[1]) for row in rows], total


def get_monitoring_summary_for_org(
    db: Session,
    organization_id: uuid.UUID,
) -> dict[str, Any]:
    """Aggregate tenant-scoped operational monitoring metrics."""
    db_ok = check_database_connection()
    worker_health = check_worker_health(db, organization_id=organization_id)

    # Import stats
    import_batches = list(
        db.scalars(select(ImportBatch).where(ImportBatch.organization_id == organization_id)).all()
    )
    import_stats = {
        "total_batches": len(import_batches),
        "completed_batches": sum(1 for b in import_batches if b.status == "completed"),
        "failed_batches": sum(1 for b in import_batches if b.status == "failed"),
        "total_valid_rows": sum(int(b.valid_rows or 0) for b in import_batches),
        "total_error_rows": sum(int(b.error_rows or 0) for b in import_batches),
    }

    # CRM sync stats
    sync_logs = list(
        db.scalars(select(CrmSyncLog).where(CrmSyncLog.organization_id == organization_id)).all()
    )
    crm_stats = {
        "total_syncs": len(sync_logs),
        "succeeded": sum(1 for s in sync_logs if s.status == "success"),
        "failed": sum(1 for s in sync_logs if s.status == "failed"),
    }

    # AI request latency and token usage
    ai_runs = list(
        db.scalars(select(AiAgentRun).where(AiAgentRun.organization_id == organization_id)).all()
    )
    latencies = [
        int(out["latency_ms"])
        for r in ai_runs
        if isinstance((out := r.output_json), dict) and out.get("latency_ms") is not None
    ]
    total_tokens = sum(
        int(out.get("total_tokens", 0)) for r in ai_runs if isinstance((out := r.output_json), dict)
    )
    ai_stats = {
        "total_runs": len(ai_runs),
        "completed": sum(1 for r in ai_runs if r.status == "completed"),
        "failed": sum(1 for r in ai_runs if r.status == "failed"),
        "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else 0.0,
        "total_tokens": total_tokens,
    }

    # Recent integration errors (redacted)
    recent_sync_errors = list(
        db.scalars(
            select(CrmSyncLog)
            .where(
                CrmSyncLog.organization_id == organization_id,
                CrmSyncLog.status == "failed",
            )
            .order_by(desc(CrmSyncLog.created_at))
            .limit(10)
        ).all()
    )
    recent_webhook_errors = list(
        db.scalars(
            select(WebhookEvent)
            .where(
                WebhookEvent.organization_id == organization_id,
                WebhookEvent.status.in_(("failed", "dead_letter")),
            )
            .order_by(desc(WebhookEvent.created_at))
            .limit(10)
        ).all()
    )
    integration_errors = [
        {
            "source": "crm_sync",
            "id": str(e.id),
            "message": redact_sensitive_data(e.error_message or "Sync failed"),
            "created_at": e.created_at.isoformat(),
        }
        for e in recent_sync_errors
    ] + [
        {
            "source": f"webhook:{w.provider}",
            "id": str(w.id),
            "message": redact_sensitive_data(w.error_message or "Webhook processing failed"),
            "created_at": w.created_at.isoformat(),
        }
        for w in recent_webhook_errors
    ]

    total_jobs = sum(worker_health.queue_counts.values())
    return {
        "api_status": "ok",
        "database_status": "connected" if db_ok else "unreachable",
        "worker_health": worker_health.model_dump(mode="json"),
        "jobs": {
            "total": total_jobs,
            **worker_health.queue_counts,
        },
        "imports": import_stats,
        "crm_sync": crm_stats,
        "ai_research": ai_stats,
        "integration_errors": integration_errors[:15],
    }
