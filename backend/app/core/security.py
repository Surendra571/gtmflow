import base64
import hashlib
import hmac
import json
import time
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import Settings
from app.core.exceptions import AppError


def _derive_fernet_key(raw_key: str) -> bytes:
    """Return a valid 32-byte URL-safe base64 Fernet key from config."""
    if raw_key:
        try:
            Fernet(raw_key.encode("utf-8"))
            return raw_key.encode("utf-8")
        except Exception:
            digest = hashlib.sha256(raw_key.encode("utf-8")).digest()
            return base64.urlsafe_b64encode(digest)
    # Fallback only for local dev/test when CREDENTIALS_ENCRYPTION_KEY is unset
    digest = hashlib.sha256(b"gtmflow-dev-ephemeral-key").digest()
    return base64.urlsafe_b64encode(digest)


def encrypt_credentials(payload: dict[str, Any], settings: Settings) -> str:
    """Encrypt credential dictionary using Fernet symmetric encryption."""
    fernet = Fernet(_derive_fernet_key(settings.credentials_encryption_key))
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return fernet.encrypt(raw).decode("utf-8")


def decrypt_credentials(token: str, settings: Settings) -> dict[str, Any]:
    """Decrypt stored credential ciphertext."""
    fernet = Fernet(_derive_fernet_key(settings.credentials_encryption_key))
    try:
        raw = fernet.decrypt(token.encode("utf-8"))
        return dict(json.loads(raw.decode("utf-8")))
    except (InvalidToken, ValueError) as exc:
        raise AppError(
            code="CREDENTIAL_DECRYPT_ERROR",
            message="Unable to decrypt stored integration credentials.",
            status_code=500,
        ) from exc


def sign_oauth_state(payload: dict[str, Any], settings: Settings, ttl_seconds: int = 600) -> str:
    """Create an HMAC-signed, expiring OAuth state token for CSRF protection."""
    secret = _derive_fernet_key(settings.credentials_encryption_key)
    data = {**payload, "exp": int(time.time()) + ttl_seconds}
    encoded = base64.urlsafe_b64encode(
        json.dumps(data, separators=(",", ":"), sort_keys=True).encode("utf-8")
    ).decode("utf-8")
    sig = hmac.new(secret, encoded.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{encoded}.{sig}"


def verify_oauth_state(state: str, settings: Settings) -> dict[str, Any]:
    """Verify HMAC signature and expiration of an OAuth state token."""
    if "." not in state:
        raise AppError(
            code="INVALID_OAUTH_STATE", message="Malformed OAuth state.", status_code=400
        )
    encoded, sig = state.rsplit(".", 1)
    secret = _derive_fernet_key(settings.credentials_encryption_key)
    expected_sig = hmac.new(secret, encoded.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        raise AppError(
            code="INVALID_OAUTH_STATE",
            message="OAuth state signature mismatch (CSRF check failed).",
            status_code=400,
        )
    try:
        data = dict(json.loads(base64.urlsafe_b64decode(encoded.encode("utf-8")).decode("utf-8")))
    except Exception as exc:
        raise AppError(
            code="INVALID_OAUTH_STATE",
            message="Corrupt OAuth state payload.",
            status_code=400,
        ) from exc

    if int(data.get("exp", 0)) < int(time.time()):
        raise AppError(
            code="EXPIRED_OAUTH_STATE",
            message="OAuth state has expired.",
            status_code=400,
        )
    return data
