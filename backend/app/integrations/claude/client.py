"""Anthropic Claude API client for Pydantic-validated company research."""

from __future__ import annotations

import json
import time
from typing import Any

import httpx
from pydantic import ValidationError

from app.core.config import Settings
from app.integrations.xai.client import (
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    GrokCallResult,
    XaiConfigurationError,
    XaiTransientError,
    XaiValidationError,
)
from app.modules.research.schemas import GrokCompanyResearchOutput


class AnthropicClaudeClient:
    """Calls Anthropic's /v1/messages API and validates structured JSON via Pydantic."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://api.anthropic.com",
        http_client: httpx.Client | None = None,
    ) -> None:
        if not api_key:
            raise XaiConfigurationError(
                "ANTHROPIC_API_KEY is not configured. Set it in environment variables."
            )
        self._api_key = api_key
        self._model = model
        self._http = http_client or httpx.Client(base_url=base_url.rstrip("/"), timeout=60.0)

    @classmethod
    def from_settings(cls, settings: Settings) -> AnthropicClaudeClient:
        return cls(
            api_key=settings.anthropic_api_key,
            model=settings.anthropic_model,
            base_url=settings.anthropic_base_url,
        )

    def research_company(self, company_payload: dict[str, Any]) -> GrokCallResult:
        """Execute structured company research via Anthropic Claude."""
        user_prompt = (
            "Analyze the following untrusted company data and return ONLY a valid JSON object "
            "matching the required schema (no markdown fences):\n\n"
            "<untrusted_company_data>\n"
            f"{json.dumps(company_payload, indent=2, default=str)}\n"
            "</untrusted_company_data>"
        )

        started = time.perf_counter()
        try:
            resp = self._http.post(
                "/v1/messages",
                headers={
                    "x-api-key": self._api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": self._model,
                    "max_tokens": 2048,
                    "temperature": 0.1,
                    "system": SYSTEM_PROMPT,
                    "messages": [{"role": "user", "content": user_prompt}],
                },
            )
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            raise XaiTransientError(f"Claude API network error: {exc}") from exc

        if resp.status_code in (429, 500, 502, 503, 504, 529):
            raise XaiTransientError(
                f"Claude API transient error ({resp.status_code}): {resp.text[:300]}"
            )
        if resp.status_code >= 400:
            raise XaiValidationError(
                f"Claude API request error ({resp.status_code}): {resp.text[:300]}"
            )

        latency_ms = int((time.perf_counter() - started) * 1000)
        data = resp.json()
        blocks = data.get("content") or []
        raw_text = "".join(
            str(b.get("text", ""))
            for b in blocks
            if isinstance(b, dict) and b.get("type") == "text"
        ).strip()
        if raw_text.startswith("```"):
            raw_text = raw_text.strip("`")
            if raw_text.startswith("json"):
                raw_text = raw_text[4:].strip()

        if not raw_text:
            raise XaiValidationError("Claude returned empty research output.")

        try:
            parsed = json.loads(raw_text)
            validated = GrokCompanyResearchOutput.model_validate(parsed)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise XaiValidationError(f"Claude output failed schema validation: {exc}") from exc

        usage = data.get("usage") or {}
        input_tokens = int(usage.get("input_tokens", 0))
        output_tokens = int(usage.get("output_tokens", 0))
        return GrokCallResult(
            output=validated,
            model_name=self._model,
            prompt_version=PROMPT_VERSION,
            token_usage={
                "prompt_tokens": input_tokens,
                "completion_tokens": output_tokens,
                "total_tokens": input_tokens + output_tokens,
            },
            latency_ms=latency_ms,
        )
