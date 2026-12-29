"""Secret and sensitive PII redaction helpers for audit logs and structured logging."""

from __future__ import annotations

import re
from typing import Any

SENSITIVE_KEY_TOKENS = (
    "secret",
    "token",
    "password",
    "api_key",
    "apikey",
    "authorization",
    "credential",
    "private_key",
    "ssn",
    "credit_card",
    "card_number",
    "cvv",
)

PII_MASK_KEYS = (
    "phone",
    "mobile",
    "personal_email",
    "email",
)

_BEARER_RE = re.compile(r"Bearer\s+[A-Za-z0-9._\-+/=]+", re.IGNORECASE)


def _mask_email(value: str) -> str:
    if "@" not in value:
        return "[REDACTED_PII]"
    local, domain = value.split("@", 1)
    prefix = local[:2] if len(local) > 2 else local[:1]
    return f"{prefix}***@{domain}"


def redact_sensitive_data(value: Any, *, key_hint: str | None = None) -> Any:
    """Recursively redact secrets and sensitive personal data from dicts/lists/strings."""
    if isinstance(value, dict):
        return {str(k): redact_sensitive_data(v, key_hint=str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_sensitive_data(item, key_hint=key_hint) for item in value]

    lower_key = (key_hint or "").lower()
    if any(tok in lower_key for tok in SENSITIVE_KEY_TOKENS):
        return "[REDACTED]"

    if isinstance(value, str):
        if any(pii in lower_key for pii in PII_MASK_KEYS):
            if "email" in lower_key:
                return _mask_email(value)
            if len(value) > 4:
                return f"***{value[-4:]}"
            return "[REDACTED_PII]"
        return _BEARER_RE.sub("Bearer [REDACTED]", value)

    return value
