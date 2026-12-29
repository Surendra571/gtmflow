from collections.abc import Callable
from typing import Any

import httpx


class HubSpotTransientError(Exception):
    """Raised on HubSpot 429 rate-limits, 5xx errors, or network timeouts (retryable)."""

    def __init__(self, message: str, retry_after: int | None = None) -> None:
        self.retry_after = retry_after
        super().__init__(message)


class HubSpotPermanentError(Exception):
    """Raised on HubSpot 400/403/404/422 validation errors (never retried)."""


class HubSpotAuthError(Exception):
    """Raised when HubSpot returns 401 and token refresh is unavailable or fails."""


class HubSpotClient:
    """HubSpot CRM v3 API client with token refresh, rate-limit handling, and zero token logging."""

    def __init__(
        self,
        *,
        access_token: str,
        refresh_token: str | None = None,
        client_id: str = "",
        client_secret: str = "",
        base_url: str = "https://api.hubapi.com",
        http_client: httpx.Client | None = None,
        on_token_refresh: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self._access_token = access_token
        self._refresh_token = refresh_token
        self._client_id = client_id
        self._client_secret = client_secret
        self._base_url = base_url.rstrip("/")
        self._http = http_client or httpx.Client(base_url=self._base_url, timeout=15.0)
        self._on_token_refresh = on_token_refresh

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._access_token}",
            "Content-Type": "application/json",
        }

    def _refresh_access_token(self) -> bool:
        if not (self._refresh_token and self._client_id and self._client_secret):
            return False
        resp = self._http.post(
            "/oauth/v1/token",
            data={
                "grant_type": "refresh_token",
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "refresh_token": self._refresh_token,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if resp.status_code != 200:
            return False
        data = resp.json()
        self._access_token = data["access_token"]
        if data.get("refresh_token"):
            self._refresh_token = data["refresh_token"]
        if self._on_token_refresh:
            self._on_token_refresh(
                {
                    "access_token": self._access_token,
                    "refresh_token": self._refresh_token,
                    "expires_in": data.get("expires_in"),
                }
            )
        return True

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        retry_on_401: bool = True,
    ) -> dict[str, Any]:
        try:
            resp = self._http.request(method, path, headers=self._headers(), json=json_body)
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            raise HubSpotTransientError(f"HubSpot network error: {exc}") from exc

        if resp.status_code == 401 and retry_on_401 and self._refresh_access_token():
            return self._request(method, path, json_body=json_body, retry_on_401=False)

        if resp.status_code == 401:
            raise HubSpotAuthError("HubSpot rejected credentials (401 Unauthorized).")

        if resp.status_code == 429:
            retry_after_raw = resp.headers.get("Retry-After")
            retry_after = (
                int(retry_after_raw) if retry_after_raw and retry_after_raw.isdigit() else 5
            )
            raise HubSpotTransientError(
                "HubSpot rate limit exceeded (429).",
                retry_after=retry_after,
            )

        if resp.status_code >= 500:
            raise HubSpotTransientError(f"HubSpot server error ({resp.status_code}).")

        if resp.status_code >= 400:
            detail = resp.text[:400]
            raise HubSpotPermanentError(f"HubSpot HTTP {resp.status_code}: {detail}")

        if resp.status_code == 204 or not resp.text:
            return {}
        return dict(resp.json())

    def verify_connection(self) -> dict[str, Any]:
        """Verify live HubSpot connectivity by fetching account info or 1 company property."""
        return self._request("GET", "/crm/v3/properties/companies?limit=1")

    def fetch_properties(self, object_type: str = "companies") -> list[dict[str, Any]]:
        data = self._request("GET", f"/crm/v3/properties/{object_type}")
        return list(data.get("results", []))

    def search_company_by_domain(self, domain: str) -> str | None:
        data = self._request(
            "POST",
            "/crm/v3/objects/companies/search",
            json_body={
                "filterGroups": [
                    {"filters": [{"propertyName": "domain", "operator": "EQ", "value": domain}]}
                ],
                "limit": 1,
            },
        )
        results = data.get("results", [])
        return str(results[0]["id"]) if results else None

    def create_company(self, properties: dict[str, Any]) -> dict[str, Any]:
        return self._request(
            "POST", "/crm/v3/objects/companies", json_body={"properties": properties}
        )

    def update_company(self, company_id: str, properties: dict[str, Any]) -> dict[str, Any]:
        return self._request(
            "PATCH",
            f"/crm/v3/objects/companies/{company_id}",
            json_body={"properties": properties},
        )

    def search_contact_by_email(self, email: str) -> str | None:
        data = self._request(
            "POST",
            "/crm/v3/objects/contacts/search",
            json_body={
                "filterGroups": [
                    {"filters": [{"propertyName": "email", "operator": "EQ", "value": email}]}
                ],
                "limit": 1,
            },
        )
        results = data.get("results", [])
        return str(results[0]["id"]) if results else None

    def create_contact(self, properties: dict[str, Any]) -> dict[str, Any]:
        return self._request(
            "POST", "/crm/v3/objects/contacts", json_body={"properties": properties}
        )

    def update_contact(self, contact_id: str, properties: dict[str, Any]) -> dict[str, Any]:
        return self._request(
            "PATCH",
            f"/crm/v3/objects/contacts/{contact_id}",
            json_body={"properties": properties},
        )

    def associate_contact_to_company(self, contact_id: str, company_id: str) -> dict[str, Any]:
        return self._request(
            "PUT",
            f"/crm/v3/objects/contacts/{contact_id}/associations/companies/{company_id}/contact_to_company",
        )
