import uuid
from datetime import UTC, datetime
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import encrypt_credentials, sign_oauth_state, verify_oauth_state
from app.database.models import (
    Account,
    BackgroundJob,
    CrmConnection,
    CrmFieldMapping,
    CrmSyncLog,
)
from app.database.session import get_db
from app.integrations.hubspot.client import HubSpotAuthError, HubSpotClient, HubSpotTransientError
from app.modules.approvals.service import verify_approval_for_crm_sync
from app.modules.audit.activity import record_activity_event
from app.modules.auth.context import AuthContext
from app.modules.auth.dependencies import (
    get_auth_context,
    require_permission,
    require_writable_org,
)
from app.modules.auth.permissions import Permission
from app.modules.crm.schemas import (
    CrmSyncLogResponse,
    CrmSyncTriggerRequest,
    CrmSyncTriggerResponse,
    FieldMappingItem,
    HubSpotConnectionStatusResponse,
    HubSpotOAuthAuthorizeResponse,
    HubSpotOAuthCallbackRequest,
    HubSpotTokenConnectRequest,
    SaveFieldMappingsRequest,
)
from app.modules.crm.service import (
    build_hubspot_client_for_org,
    get_hubspot_connection,
    seed_default_mappings_if_empty,
)
from app.modules.crm.tasks import sync_account_to_hubspot_task

router = APIRouter(tags=["crm"])


@router.get("/integrations/hubspot", response_model=HubSpotConnectionStatusResponse)
def get_hubspot_status(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> HubSpotConnectionStatusResponse:
    """Return HubSpot connection status and health (never returns raw tokens)."""
    conn = get_hubspot_connection(db, ctx.organization.id)
    if conn is None or not conn.is_active:
        return HubSpotConnectionStatusResponse(
            connected=False,
            health="not_connected",
        )
    meta = conn.metadata_json or {}
    return HubSpotConnectionStatusResponse(
        connected=True,
        auth_mode=str(meta.get("auth_mode", "token")),
        portal_id=conn.portal_id,
        last_verified_at=conn.last_verified_at,
        health="healthy" if conn.last_verified_at else "unverified",
    )


@router.get(
    "/integrations/hubspot/oauth/authorize",
    response_model=HubSpotOAuthAuthorizeResponse,
)
def hubspot_oauth_authorize(
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.INTEGRATIONS_CONFIGURE)),
) -> HubSpotOAuthAuthorizeResponse:
    """Generate HubSpot OAuth URL with HMAC-signed CSRF state token."""
    settings = get_settings()
    if not settings.hubspot_client_id:
        raise AppError(
            code="HUBSPOT_OAUTH_NOT_CONFIGURED",
            message="HUBSPOT_CLIENT_ID is not configured on the server.",
            status_code=503,
        )

    state = sign_oauth_state(
        {
            "organization_id": str(ctx.organization.id),
            "user_id": str(ctx.user_profile.id) if ctx.user_profile else "",
            "nonce": uuid.uuid4().hex,
        },
        settings,
    )
    scopes = (
        "crm.objects.companies.read crm.objects.companies.write "
        "crm.objects.contacts.read crm.objects.contacts.write "
        "crm.schemas.companies.read"
    )
    params = urlencode(
        {
            "client_id": settings.hubspot_client_id,
            "redirect_uri": settings.hubspot_redirect_uri,
            "scope": scopes,
            "state": state,
        }
    )
    return HubSpotOAuthAuthorizeResponse(
        authorize_url=f"https://app.hubspot.com/oauth/authorize?{params}",
        state=state,
    )


@router.post(
    "/integrations/hubspot/oauth/callback",
    response_model=HubSpotConnectionStatusResponse,
)
def hubspot_oauth_callback(
    payload: HubSpotOAuthCallbackRequest,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.INTEGRATIONS_CONFIGURE)),
    db: Session = Depends(get_db),
) -> HubSpotConnectionStatusResponse:
    """Validate OAuth CSRF state, exchange code for tokens, and encrypt credentials."""
    settings = get_settings()
    state_data = verify_oauth_state(payload.state, settings)
    if state_data.get("organization_id") != str(ctx.organization.id):
        raise AppError(
            code="INVALID_OAUTH_STATE",
            message="OAuth state organization mismatch (CSRF check failed).",
            status_code=400,
        )

    if not settings.hubspot_client_id or not settings.hubspot_client_secret:
        raise AppError(
            code="HUBSPOT_OAUTH_NOT_CONFIGURED",
            message="HubSpot OAuth client credentials are not configured.",
            status_code=503,
        )

    resp = httpx.post(
        f"{settings.hubspot_api_base_url.rstrip('/')}/oauth/v1/token",
        data={
            "grant_type": "authorization_code",
            "client_id": settings.hubspot_client_id,
            "client_secret": settings.hubspot_client_secret,
            "redirect_uri": settings.hubspot_redirect_uri,
            "code": payload.code,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=15.0,
    )
    if resp.status_code != 200:
        raise AppError(
            code="HUBSPOT_OAUTH_EXCHANGE_FAILED",
            message=f"HubSpot token exchange failed ({resp.status_code}).",
            status_code=400,
        )
    token_data = resp.json()
    encrypted = encrypt_credentials(
        {
            "access_token": token_data["access_token"],
            "refresh_token": token_data.get("refresh_token"),
            "expires_in": token_data.get("expires_in"),
        },
        settings,
    )

    conn = get_hubspot_connection(db, ctx.organization.id)
    now = datetime.now(UTC)
    if conn is None:
        conn = CrmConnection(
            organization_id=ctx.organization.id,
            provider="hubspot",
            encrypted_credentials=encrypted,
            is_active=True,
            last_verified_at=now,
            metadata_json={"auth_mode": "oauth"},
        )
        db.add(conn)
        db.flush()
    else:
        conn.encrypted_credentials = encrypted
        conn.is_active = True
        conn.last_verified_at = now
        conn.metadata_json = {"auth_mode": "oauth"}

    seed_default_mappings_if_empty(db, ctx.organization.id, conn)
    db.commit()

    return HubSpotConnectionStatusResponse(
        connected=True,
        auth_mode="oauth",
        portal_id=conn.portal_id,
        last_verified_at=conn.last_verified_at,
        health="healthy",
    )


@router.put("/integrations/hubspot/token", response_model=HubSpotConnectionStatusResponse)
def connect_hubspot_token(
    payload: HubSpotTokenConnectRequest,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.INTEGRATIONS_CONFIGURE)),
    db: Session = Depends(get_db),
) -> HubSpotConnectionStatusResponse:
    """Verify live HubSpot Private App / sandbox token and store encrypted credentials."""
    settings = get_settings()
    client = HubSpotClient(
        access_token=payload.access_token,
        base_url=settings.hubspot_api_base_url,
    )
    try:
        client.verify_connection()
    except (HubSpotAuthError, HubSpotTransientError) as exc:
        raise AppError(
            code="HUBSPOT_VERIFICATION_FAILED",
            message=f"Could not verify HubSpot token: {exc}",
            status_code=400,
        ) from exc

    encrypted = encrypt_credentials({"access_token": payload.access_token}, settings)
    now = datetime.now(UTC)
    conn = get_hubspot_connection(db, ctx.organization.id)
    if conn is None:
        conn = CrmConnection(
            organization_id=ctx.organization.id,
            provider="hubspot",
            portal_id=payload.portal_id,
            encrypted_credentials=encrypted,
            is_active=True,
            last_verified_at=now,
            metadata_json={"auth_mode": "private_app_token"},
        )
        db.add(conn)
        db.flush()
    else:
        conn.portal_id = payload.portal_id or conn.portal_id
        conn.encrypted_credentials = encrypted
        conn.is_active = True
        conn.last_verified_at = now
        conn.metadata_json = {"auth_mode": "private_app_token"}

    seed_default_mappings_if_empty(db, ctx.organization.id, conn)
    db.commit()

    return HubSpotConnectionStatusResponse(
        connected=True,
        auth_mode="private_app_token",
        portal_id=conn.portal_id,
        last_verified_at=conn.last_verified_at,
        health="healthy",
    )


@router.get("/integrations/hubspot/properties")
def list_hubspot_properties(
    object_type: str = Query(default="companies"),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[dict[str, str]]:
    """Fetch supported HubSpot CRM properties using tenant's encrypted credentials."""
    client, _ = build_hubspot_client_for_org(db, ctx.organization.id)
    props = client.fetch_properties(object_type)
    return [{"name": str(p.get("name", "")), "label": str(p.get("label", ""))} for p in props]


@router.get("/integrations/hubspot/mappings", response_model=list[FieldMappingItem])
def get_field_mappings(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[FieldMappingItem]:
    conn = get_hubspot_connection(db, ctx.organization.id)
    if conn is None:
        return []
    rows = list(
        db.scalars(
            select(CrmFieldMapping).where(CrmFieldMapping.crm_connection_id == conn.id)
        ).all()
    )
    return [
        FieldMappingItem(
            source_field=r.source_field,
            target_property=r.target_property,
            direction=r.direction,
            is_required=r.is_required,
        )
        for r in rows
    ]


@router.put("/integrations/hubspot/mappings", response_model=list[FieldMappingItem])
def save_field_mappings(
    payload: SaveFieldMappingsRequest,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.INTEGRATIONS_CONFIGURE)),
    db: Session = Depends(get_db),
) -> list[FieldMappingItem]:
    conn = get_hubspot_connection(db, ctx.organization.id)
    if conn is None:
        raise AppError(
            code="HUBSPOT_NOT_CONNECTED",
            message="Connect HubSpot before configuring field mappings.",
            status_code=422,
        )

    existing = list(
        db.scalars(
            select(CrmFieldMapping).where(CrmFieldMapping.crm_connection_id == conn.id)
        ).all()
    )
    for row in existing:
        db.delete(row)
    db.flush()

    for m in payload.mappings:
        db.add(
            CrmFieldMapping(
                organization_id=ctx.organization.id,
                crm_connection_id=conn.id,
                source_field=m.source_field,
                target_property=m.target_property,
                direction=m.direction,
                is_required=m.is_required,
            )
        )
    db.commit()
    return payload.mappings


@router.post(
    "/crm-sync/sync",
    response_model=CrmSyncTriggerResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def trigger_crm_sync(
    payload: CrmSyncTriggerRequest,
    ctx: AuthContext = Depends(require_writable_org),
    _perm: AuthContext = Depends(require_permission(Permission.CRM_SYNC)),
    db: Session = Depends(get_db),
) -> CrmSyncTriggerResponse:
    """Queue HubSpot CRM synchronization for human-approved accounts only."""
    conn = get_hubspot_connection(db, ctx.organization.id)
    if conn is None or not conn.is_active:
        raise AppError(
            code="HUBSPOT_NOT_CONNECTED",
            message="HubSpot integration is not connected.",
            status_code=422,
        )

    queued: list[dict[str, str]] = []
    for account_id in payload.account_ids:
        account = db.scalar(
            select(Account).where(
                Account.id == account_id,
                Account.organization_id == ctx.organization.id,
                Account.deleted_at.is_(None),
            )
        )
        if account is None:
            raise AppError(
                code="ACCOUNT_NOT_FOUND",
                message=f"Account {account_id} not found.",
                status_code=404,
            )
        # Strict human-approval gate before queuing sync
        verify_approval_for_crm_sync(db, ctx.organization.id, account)

        account.sync_status = "queued"
        task_res = sync_account_to_hubspot_task.delay(str(ctx.organization.id), str(account.id))
        job = BackgroundJob(
            organization_id=ctx.organization.id,
            celery_task_id=str(task_res.id),
            job_type="hubspot_sync",
            target_type="account",
            target_id=account.id,
            status="queued",
            progress=0,
        )
        db.add(job)
        db.flush()

        record_activity_event(
            db,
            organization_id=ctx.organization.id,
            event_type="crm_sync_started",
            title="CRM sync started",
            description=f"Queued HubSpot sync for approved account {account.name}.",
            status="running",
            actor_type="user",
            actor_id=ctx.user_profile.id if ctx.user_profile else None,
            account_id=account.id,
            job_id=job.id,
            metadata={"account_name": account.name},
        )
        queued.append({"account_id": str(account.id), "job_id": str(job.id)})

    db.commit()
    return CrmSyncTriggerResponse(queued_jobs=queued)


@router.get("/crm-sync/logs", response_model=list[CrmSyncLogResponse])
def list_crm_sync_logs(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[CrmSyncLogResponse]:
    """List HubSpot synchronization logs for the organization."""
    rows = list(
        db.scalars(
            select(CrmSyncLog)
            .where(CrmSyncLog.organization_id == ctx.organization.id)
            .order_by(desc(CrmSyncLog.created_at))
            .limit(50)
        ).all()
    )
    results: list[CrmSyncLogResponse] = []
    for r in rows:
        acc_name = db.scalar(select(Account.name).where(Account.id == r.account_id))
        results.append(
            CrmSyncLogResponse(
                id=str(r.id),
                account_id=str(r.account_id),
                account_name=acc_name,
                action=r.action,
                status=r.status,
                request_payload_json=r.request_payload_json,
                response_payload_json=r.response_payload_json,
                error_message=r.error_message,
                attempt_number=r.attempt_number,
                created_at=r.created_at,
            )
        )
    return results
