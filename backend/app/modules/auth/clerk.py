from dataclasses import dataclass
from typing import Any

import jwt
from jwt import PyJWKClient

from app.core.config import Settings
from app.core.exceptions import AppError


@dataclass(frozen=True)
class ClerkClaims:
    """Verified claims extracted from a Clerk-issued JWT."""

    sub: str
    email: str
    full_name: str | None
    org_id: str | None
    org_role: str | None


class ClerkTokenVerifier:
    """Verifies Clerk RS256 JWTs against Clerk's JWKS endpoint."""

    def __init__(
        self,
        jwks_url: str,
        issuer: str,
        jwk_client: Any | None = None,
    ) -> None:
        self.jwks_url = jwks_url
        self.issuer = issuer
        self._jwk_client = jwk_client

    @classmethod
    def from_settings(cls, settings: Settings) -> "ClerkTokenVerifier":
        return cls(
            jwks_url=settings.clerk_jwks_url,
            issuer=settings.clerk_issuer,
        )

    def _get_signing_key(self, token: str) -> Any:
        if self._jwk_client is not None:
            return self._jwk_client.get_signing_key_from_jwt(token)
        if not self.jwks_url:
            raise AppError(
                code="AUTH_NOT_CONFIGURED",
                message="Clerk JWKS URL is not configured on the server.",
                status_code=503,
            )
        client = PyJWKClient(self.jwks_url, cache_keys=True, lifespan=3600)
        return client.get_signing_key_from_jwt(token)

    def verify(self, token: str) -> ClerkClaims:
        """Verify token signature, expiration, and issuer, returning ClerkClaims."""
        try:
            signing_key = self._get_signing_key(token)
            decode_kwargs: dict[str, Any] = {
                "algorithms": ["RS256"],
                "options": {"require": ["sub", "exp"]},
            }
            if self.issuer:
                decode_kwargs["issuer"] = self.issuer

            payload = jwt.decode(token, signing_key.key, **decode_kwargs)
        except AppError:
            raise
        except jwt.ExpiredSignatureError as exc:
            raise AppError(
                code="TOKEN_EXPIRED",
                message="Authentication token has expired.",
                status_code=401,
            ) from exc
        except jwt.InvalidTokenError as exc:
            raise AppError(
                code="INVALID_TOKEN",
                message="Invalid authentication token.",
                status_code=401,
            ) from exc

        sub = str(payload.get("sub", "")).strip()
        if not sub:
            raise AppError(
                code="INVALID_TOKEN",
                message="Token missing subject claim.",
                status_code=401,
            )

        email = str(payload.get("email") or payload.get("primary_email") or f"{sub}@clerk.local")
        full_name = payload.get("name") or payload.get("full_name")
        org_id = payload.get("org_id")
        org_role = payload.get("org_role")

        return ClerkClaims(
            sub=sub,
            email=email,
            full_name=str(full_name) if full_name else None,
            org_id=str(org_id) if org_id else None,
            org_role=str(org_role) if org_role else None,
        )
