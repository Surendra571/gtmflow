import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.security import decrypt_credentials, encrypt_credentials
from app.database.models import (
    Account,
    AccountContact,
    AuditLog,
    BackgroundJob,
    Contact,
    CrmConnection,
    CrmFieldMapping,
    CrmSyncLog,
)
from app.integrations.hubspot.client import (
    HubSpotClient,
    HubSpotPermanentError,
    HubSpotTransientError,
)
from app.modules.approvals.service import verify_approval_for_crm_sync
from app.modules.audit.activity import record_activity_event

DEFAULT_HUBSPOT_MAPPINGS = [
    {
        "source_field": "name",
        "target_property": "name",
        "direction": "outbound",
        "is_required": True,
    },
    {
        "source_field": "normalized_domain",
        "target_property": "domain",
        "direction": "outbound",
        "is_required": True,
    },
    {
        "source_field": "industry",
        "target_property": "industry",
        "direction": "outbound",
        "is_required": False,
    },
    {
        "source_field": "hq_country",
        "target_property": "country",
        "direction": "outbound",
        "is_required": False,
    },
]


def get_hubspot_connection(db: Session, organization_id: uuid.UUID) -> CrmConnection | None:
    return db.scalar(
        select(CrmConnection).where(
            CrmConnection.organization_id == organization_id,
            CrmConnection.provider == "hubspot",
            CrmConnection.deleted_at.is_(None),
        )
    )


def seed_default_mappings_if_empty(
    db: Session,
    organization_id: uuid.UUID,
    conn: CrmConnection,
) -> None:
    existing = db.scalar(
        select(CrmFieldMapping.id).where(CrmFieldMapping.crm_connection_id == conn.id)
    )
    if existing is None:
        for item in DEFAULT_HUBSPOT_MAPPINGS:
            db.add(
                CrmFieldMapping(
                    organization_id=organization_id,
                    crm_connection_id=conn.id,
                    source_field=str(item["source_field"]),
                    target_property=str(item["target_property"]),
                    direction=str(item["direction"]),
                    is_required=bool(item["is_required"]),
                )
            )


def build_hubspot_client_for_org(
    db: Session,
    organization_id: uuid.UUID,
    settings: Settings | None = None,
    http_client: httpx.Client | None = None,
) -> tuple[HubSpotClient, CrmConnection]:
    cfg = settings or get_settings()
    conn = get_hubspot_connection(db, organization_id)
    if conn is None or not conn.is_active:
        raise AppError(
            code="HUBSPOT_NOT_CONNECTED",
            message="HubSpot integration is not connected for this organization.",
            status_code=422,
        )

    creds = decrypt_credentials(conn.encrypted_credentials, cfg)
    access_token = str(creds.get("access_token", ""))
    refresh_token = creds.get("refresh_token")

    def _on_refresh(new_tokens: dict[str, Any]) -> None:
        updated = {**creds, **new_tokens}
        conn.encrypted_credentials = encrypt_credentials(updated, cfg)
        db.commit()

    client = HubSpotClient(
        access_token=access_token,
        refresh_token=str(refresh_token) if refresh_token else None,
        client_id=cfg.hubspot_client_id,
        client_secret=cfg.hubspot_client_secret,
        base_url=cfg.hubspot_api_base_url,
        http_client=http_client,
        on_token_refresh=_on_refresh,
    )
    return client, conn


def _build_company_properties(
    account: Account,
    mappings: list[CrmFieldMapping],
) -> dict[str, Any]:
    props: dict[str, Any] = {}
    if not mappings:
        if account.name:
            props["name"] = account.name
        if account.normalized_domain:
            props["domain"] = account.normalized_domain
        if account.industry:
            props["industry"] = account.industry
        return props

    for m in mappings:
        val = getattr(account, m.source_field, None)
        if val is not None:
            props[m.target_property] = val
    return props


def sync_approved_account_sync(
    db: Session,
    *,
    organization_id: uuid.UUID,
    account_id: uuid.UUID,
    hubspot_client: HubSpotClient | None = None,
    attempt_number: int = 1,
) -> CrmSyncLog:
    """Synchronize an approved account and its contacts to HubSpot idempotently.

    - Strictly requires verified human approval (verify_approval_for_crm_sync).
    - Never claims success unless HubSpot confirms 2xx.
    """
    account = db.scalar(
        select(Account).where(
            Account.id == account_id,
            Account.organization_id == organization_id,
            Account.deleted_at.is_(None),
        )
    )
    if account is None:
        raise AppError(code="ACCOUNT_NOT_FOUND", message="Account not found.", status_code=404)

    # Human-in-the-loop gate
    verify_approval_for_crm_sync(db, organization_id, account)

    conn = get_hubspot_connection(db, organization_id)
    if conn is None or not conn.is_active:
        raise AppError(
            code="HUBSPOT_NOT_CONNECTED",
            message="HubSpot integration is not connected.",
            status_code=422,
        )

    client = hubspot_client
    if client is None:
        client, conn = build_hubspot_client_for_org(db, organization_id)

    mappings = list(
        db.scalars(
            select(CrmFieldMapping).where(CrmFieldMapping.crm_connection_id == conn.id)
        ).all()
    )
    company_props = _build_company_properties(account, mappings)

    job = db.scalar(
        select(BackgroundJob).where(
            BackgroundJob.organization_id == organization_id,
            BackgroundJob.target_type == "account",
            BackgroundJob.target_id == account.id,
            BackgroundJob.job_type == "hubspot_sync",
            BackgroundJob.status.in_(["queued", "running"]),
        )
    )
    if job:
        job.status = "running"
        job.started_at = datetime.now(UTC)
        db.commit()

    action_name = "create_company"
    try:
        hs_company_id = account.hubspot_company_id
        if not hs_company_id and account.normalized_domain:
            hs_company_id = client.search_company_by_domain(account.normalized_domain)

        if hs_company_id:
            action_name = "update_company"
            hs_resp = client.update_company(hs_company_id, company_props)
        else:
            action_name = "create_company"
            hs_resp = client.create_company(company_props)
            hs_company_id = str(hs_resp.get("id", ""))

        account.hubspot_company_id = hs_company_id

        # Sync linked contacts idempotently & associate with company
        contacts = list(
            db.scalars(
                select(Contact)
                .join(AccountContact, AccountContact.contact_id == Contact.id)
                .where(
                    AccountContact.account_id == account.id,
                    Contact.organization_id == organization_id,
                    Contact.deleted_at.is_(None),
                )
            ).all()
        )
        synced_contact_ids: list[str] = []
        for contact in contacts:
            c_props: dict[str, Any] = {}
            if contact.normalized_email:
                c_props["email"] = contact.normalized_email
            if contact.first_name:
                c_props["firstname"] = contact.first_name
            if contact.last_name:
                c_props["lastname"] = contact.last_name
            if contact.title:
                c_props["jobtitle"] = contact.title

            if not c_props:
                continue

            hs_contact_id = contact.hubspot_contact_id
            if not hs_contact_id and contact.normalized_email:
                hs_contact_id = client.search_contact_by_email(contact.normalized_email)

            if hs_contact_id:
                client.update_contact(hs_contact_id, c_props)
            else:
                c_resp = client.create_contact(c_props)
                hs_contact_id = str(c_resp.get("id", ""))

            contact.hubspot_contact_id = hs_contact_id
            if hs_contact_id and hs_company_id:
                client.associate_contact_to_company(hs_contact_id, hs_company_id)
                synced_contact_ids.append(hs_contact_id)

        account.sync_status = "synced"
        account.last_synced_at = datetime.now(UTC)

        sync_log = CrmSyncLog(
            organization_id=organization_id,
            account_id=account.id,
            crm_connection_id=conn.id,
            action=action_name,
            status="success",
            request_payload_json={
                "company_properties": company_props,
                "contacts_count": len(synced_contact_ids),
            },
            response_payload_json={
                "hubspot_company_id": hs_company_id,
                "hubspot_contact_ids": synced_contact_ids,
            },
            attempt_number=attempt_number,
        )
        db.add(sync_log)
        db.add(
            AuditLog(
                organization_id=organization_id,
                actor_type="system",
                action="crm.hubspot_sync_succeeded",
                resource_type="account",
                resource_id=account.id,
                metadata_json={"hubspot_company_id": hs_company_id},
            )
        )
        record_activity_event(
            db,
            organization_id=organization_id,
            event_type="crm_sync_completed",
            title="CRM sync completed",
            description=f"Synced {account.name} to HubSpot ({hs_company_id}).",
            status="success",
            actor_type="worker",
            account_id=account.id,
            job_id=job.id if job else None,
            metadata={
                "hubspot_company_id": hs_company_id,
                "contacts_synced": len(synced_contact_ids),
            },
        )
        if job:
            job.status = "completed"
            job.progress = 100
            job.finished_at = datetime.now(UTC)
        db.commit()
        db.refresh(sync_log)
        return sync_log

    except (HubSpotTransientError, HubSpotPermanentError, Exception) as exc:
        account.sync_status = "failed"
        fail_log = CrmSyncLog(
            organization_id=organization_id,
            account_id=account.id,
            crm_connection_id=conn.id,
            action=action_name,
            status="failed",
            request_payload_json={"company_properties": company_props},
            error_message=str(exc),
            attempt_number=attempt_number,
        )
        db.add(fail_log)
        record_activity_event(
            db,
            organization_id=organization_id,
            event_type="crm_sync_failed",
            title="CRM sync failed",
            description=f"HubSpot sync failed for {account.name}: {exc}",
            status="failed",
            actor_type="worker",
            account_id=account.id,
            job_id=job.id if job else None,
            metadata={"error": str(exc)},
        )
        if job:
            job.status = "failed"
            job.error_message = str(exc)
            job.finished_at = datetime.now(UTC)
        db.commit()
        raise
