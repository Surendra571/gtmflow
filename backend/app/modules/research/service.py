import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.models import (
    Account,
    AiAgentRun,
    AiResearch,
    AiResearchSource,
    AuditLog,
    BackgroundJob,
    BuyingSignal,
    IcpProfile,
)
from app.integrations.claude.client import AnthropicClaudeClient
from app.integrations.xai.client import PROMPT_VERSION, XaiGrokClient
from app.modules.approvals.service import create_approval_request
from app.modules.audit.activity import record_activity_event


def build_research_input(
    db: Session,
    organization_id: uuid.UUID,
    account: Account,
) -> dict[str, Any]:
    """Assemble research input context from account, enrichment, ICP profile, and signals."""
    profile = db.scalar(
        select(IcpProfile)
        .where(
            IcpProfile.organization_id == organization_id,
            IcpProfile.is_active.is_(True),
            IcpProfile.deleted_at.is_(None),
        )
        .order_by(desc(IcpProfile.updated_at))
    )
    signals = list(
        db.scalars(
            select(BuyingSignal).where(
                BuyingSignal.organization_id == organization_id,
                BuyingSignal.account_id == account.id,
            )
        ).all()
    )

    return {
        "company_name": account.name,
        "website": account.website_url,
        "domain": account.normalized_domain or account.domain,
        "industry": account.industry,
        "employee_range": account.employee_range,
        "employee_count": account.employee_count,
        "country": account.hq_country,
        "existing_enrichment": (account.metadata_json or {}).get("enrichment_provenance"),
        "icp_profile": {
            "name": profile.name if profile else None,
            "current_score": account.icp_score,
            "current_tier": account.icp_tier,
        },
        "existing_buying_signals": [
            {
                "type": s.signal_type,
                "title": s.title,
                "confidence": s.confidence,
                "evidence": s.evidence_snippet,
            }
            for s in signals
        ],
    }


def run_company_research_sync(
    db: Session,
    organization_id: uuid.UUID,
    account_id: uuid.UUID,
    xai_client: XaiGrokClient | None = None,
) -> AiResearch:
    """Execute xAI Grok research, validate via Pydantic, and persist results.

    Never automatically approves the account or triggers CRM sync.
    """
    account = db.scalar(
        select(Account).where(
            Account.id == account_id,
            Account.organization_id == organization_id,
            Account.deleted_at.is_(None),
        )
    )
    if account is None:
        raise ValueError(f"Account {account_id} not found for organization {organization_id}.")

    settings = get_settings()
    if xai_client is not None:
        client = xai_client
    elif settings.ai_provider == "anthropic" and settings.anthropic_api_key:
        client = AnthropicClaudeClient.from_settings(settings)
    elif settings.xai_api_key:
        client = XaiGrokClient.from_settings(settings)
    elif settings.ai_provider == "anthropic":
        client = AnthropicClaudeClient.from_settings(settings)
    else:
        client = XaiGrokClient.from_settings(settings)

    job = db.scalar(
        select(BackgroundJob).where(
            BackgroundJob.organization_id == organization_id,
            BackgroundJob.target_type == "account",
            BackgroundJob.target_id == account.id,
            BackgroundJob.job_type == "ai_research",
            BackgroundJob.status.in_(["queued", "running"]),
        )
    )

    research_input = build_research_input(db, organization_id, account)
    started_at = datetime.now(UTC)
    agent_run = AiAgentRun(
        organization_id=organization_id,
        account_id=account.id,
        agent_type="company_research",
        status="running",
        input_json=research_input,
        started_at=started_at,
    )
    db.add(agent_run)
    if job:
        job.status = "running"
        job.started_at = started_at
    db.commit()

    try:
        call_result = client.research_company(research_input)
        out = call_result.output
        finished_at = datetime.now(UTC)

        structured_payload = out.model_dump(mode="json")
        structured_payload["_telemetry"] = {
            "token_usage": call_result.token_usage,
            "latency_ms": call_result.latency_ms,
        }

        research = AiResearch(
            organization_id=organization_id,
            account_id=account.id,
            model_name=call_result.model_name,
            prompt_version=call_result.prompt_version,
            overview=out.company_overview,
            business_model=out.business_model,
            pain_points_json=out.potential_pain_points,
            icp_fit_explanation=out.icp_alignment_explanation,
            outreach_angle=out.suggested_outreach_angle,
            raw_structured_json=structured_payload,
            status="completed",
        )
        db.add(research)
        db.flush()

        for src in out.sources:
            db.add(
                AiResearchSource(
                    organization_id=organization_id,
                    ai_research_id=research.id,
                    title=src.title,
                    url=str(src.url),
                    snippet=src.snippet,
                    source_type=src.source_type,
                )
            )

        for sig in out.buying_signals:
            db.add(
                BuyingSignal(
                    organization_id=organization_id,
                    account_id=account.id,
                    signal_type=sig.signal_type,
                    title=sig.title,
                    summary=sig.summary,
                    confidence=sig.confidence,
                    evidence_snippet=sig.evidence_snippet,
                    source_url=str(sig.source_url) if sig.source_url else None,
                    detected_at=finished_at,
                    metadata_json={
                        "is_verified_fact": sig.is_verified_fact,
                        "research_id": str(research.id),
                    },
                )
            )

        agent_run.status = "completed"
        agent_run.finished_at = finished_at
        agent_run.output_json = {
            "research_id": str(research.id),
            "model_name": call_result.model_name,
            "prompt_version": call_result.prompt_version,
            "token_usage": call_result.token_usage,
            "latency_ms": call_result.latency_ms,
        }

        if job:
            job.status = "completed"
            job.progress = 100
            job.finished_at = finished_at

        db.add(
            AuditLog(
                organization_id=organization_id,
                actor_type="system",
                action="account.ai_research_completed",
                resource_type="account",
                resource_id=account.id,
                metadata_json={
                    "account_name": account.name,
                    "research_id": str(research.id),
                    "model_name": call_result.model_name,
                },
            )
        )
        record_activity_event(
            db,
            organization_id=organization_id,
            event_type="research_completed",
            title="AI research completed",
            description=f"Validated xAI Grok research for {account.name}.",
            status="success",
            actor_type="ai_agent",
            account_id=account.id,
            job_id=job.id if job else None,
            metadata={
                "account_name": account.name,
                "research_id": str(research.id),
                "model_name": call_result.model_name,
            },
        )

        # IMPORTANT: Never auto-approve research; create a pending human approval request.
        create_approval_request(
            db,
            organization_id=organization_id,
            account=account,
            approval_type="ai_research_review",
            ai_research_id=research.id,
            summary=f"Review xAI Grok research for {account.name} before HubSpot sync.",
            commit=False,
        )
        db.commit()
        db.refresh(research)
        return research

    except Exception as exc:
        db.rollback()
        finished_at = datetime.now(UTC)
        failed_research = AiResearch(
            organization_id=organization_id,
            account_id=account_id,
            model_name=settings.xai_model,
            prompt_version=PROMPT_VERSION,
            status="failed",
            error_message=str(exc),
        )
        db.add(failed_research)

        run_row = db.scalar(select(AiAgentRun).where(AiAgentRun.id == agent_run.id))
        if run_row:
            run_row.status = "failed"
            run_row.error_message = str(exc)
            run_row.finished_at = finished_at

        if job:
            job_row = db.scalar(select(BackgroundJob).where(BackgroundJob.id == job.id))
            if job_row:
                job_row.status = "failed"
                job_row.error_message = str(exc)
                job_row.finished_at = finished_at

        db.commit()
        raise
