"""Cryptographic webhook signature verification for HubSpot, Clerk, and Resend."""

from __future__ import annotations

import base64
import hashlib
import hmac

from app.core.config import Settings
from app.core.exceptions import AppError


def verify_hmac_sha256_hex(secret: str, payload: bytes, provided_sig: str) -> bool:
    """Verify a hex-encoded HMAC-SHA256 signature using constant-time comparison."""
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    cleaned = provided_sig.removeprefix("sha256=").strip()
    return hmac.compare_digest(expected, cleaned)


def verify_svix_signature(
    secret: str,
    svix_id: str,
    svix_timestamp: str,
    payload: bytes,
    svix_signature: str,
) -> bool:
    """Verify Svix-style webhook signature used by Clerk and Resend."""
    if not svix_id or not svix_timestamp or not svix_signature:
        return False
    raw_secret = secret.removeprefix("whsec_")
    try:
        key = base64.b64decode(raw_secret)
    except Exception:
        key = secret.encode("utf-8")

    signed_content = f"{svix_id}.{svix_timestamp}.".encode() + payload
    expected = base64.b64encode(hmac.new(key, signed_content, hashlib.sha256).digest()).decode(
        "utf-8"
    )
    for part in svix_signature.split(" "):
        if "," in part:
            _version, sig = part.split(",", 1)
            if hmac.compare_digest(expected, sig.strip()):
                return True
    return False


def verify_provider_webhook_signature(
    *,
    provider: str,
    raw_body: bytes,
    headers: dict[str, str],
    settings: Settings,
) -> None:
    """Verify incoming webhook signature for the given provider or raise 401."""
    norm_headers = {k.lower(): v for k, v in headers.items()}
    prov = provider.lower()

    if prov == "hubspot":
        secret = settings.hubspot_webhook_secret or settings.hubspot_client_secret
        sig = norm_headers.get("x-hubspot-signature-256") or norm_headers.get(
            "x-hubspot-signature", ""
        )
        if not secret or not sig or not verify_hmac_sha256_hex(secret, raw_body, sig):
            raise AppError(
                code="INVALID_WEBHOOK_SIGNATURE",
                message="Invalid or missing HubSpot webhook signature.",
                status_code=401,
            )
        return

    if prov in ("clerk", "resend"):
        secret = (
            settings.clerk_webhook_secret if prov == "clerk" else settings.resend_webhook_secret
        )
        svix_id = norm_headers.get("svix-id", "")
        svix_ts = norm_headers.get("svix-timestamp", "")
        svix_sig = norm_headers.get("svix-signature", "")
        # Also allow standard HMAC-SHA256 fallback header if configured
        fallback_sig = norm_headers.get("x-gtmflow-signature", "")
        svix_ok = bool(secret) and verify_svix_signature(
            secret, svix_id, svix_ts, raw_body, svix_sig
        )
        hmac_ok = (
            bool(secret)
            and bool(fallback_sig)
            and verify_hmac_sha256_hex(secret, raw_body, fallback_sig)
        )
        if not (svix_ok or hmac_ok):
            raise AppError(
                code="INVALID_WEBHOOK_SIGNATURE",
                message=f"Invalid or missing {provider} webhook signature.",
                status_code=401,
            )
        return

    raise AppError(
        code="UNSUPPORTED_WEBHOOK_PROVIDER",
        message=f"Unsupported webhook provider '{provider}'.",
        status_code=400,
    )
