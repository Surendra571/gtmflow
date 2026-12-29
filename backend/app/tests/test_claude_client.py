"""Tests for Anthropic Claude API research client."""

from __future__ import annotations

import json

import httpx
import pytest

from app.integrations.claude.client import AnthropicClaudeClient
from app.integrations.xai.client import (
    XaiConfigurationError,
    XaiTransientError,
    XaiValidationError,
)


def test_claude_client_requires_api_key():
    with pytest.raises(XaiConfigurationError):
        AnthropicClaudeClient(api_key="", model="claude-3-7-sonnet-latest")


def test_claude_client_parses_structured_output_and_classifies_errors():
    valid_payload = {
        "company_overview": "SecureStack builds cloud security tooling.",
        "business_model": "B2B SaaS",
        "target_customers": "Mid-market DevSecOps teams",
        "likely_operational_challenges": ["Scaling RevOps"],
        "potential_pain_points": ["Manual CRM hygiene"],
        "buying_signals": [
            {
                "signal_type": "hiring",
                "title": "Hiring VP RevOps",
                "summary": "Expanding GTM leadership.",
                "confidence": "high",
                "evidence_snippet": "Careers page",
                "source_url": "https://securestack.example/careers",
            }
        ],
        "icp_alignment_explanation": "Matches Cybersecurity SaaS ICP.",
        "suggested_outreach_angle": "Lead with human-gated HubSpot sync.",
        "relevant_decision_maker_roles": ["VP RevOps"],
        "confidence_level": "high",
        "sources": [
            {
                "title": "Careers",
                "url": "https://securestack.example/careers",
                "snippet": "VP RevOps",
                "source_type": "web",
            }
        ],
        "research_limitations": [],
    }

    ok_http = httpx.Client(
        base_url="https://api.anthropic.com",
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(
                200,
                json={
                    "content": [{"type": "text", "text": json.dumps(valid_payload)}],
                    "usage": {"input_tokens": 200, "output_tokens": 150},
                },
            )
        ),
    )
    client = AnthropicClaudeClient(
        api_key="sk-ant-test",
        model="claude-3-7-sonnet-latest",
        http_client=ok_http,
    )
    res = client.research_company({"company_name": "SecureStack"})
    assert res.model_name == "claude-3-7-sonnet-latest"
    assert res.token_usage["total_tokens"] == 350
    assert res.output.company_overview == "SecureStack builds cloud security tooling."

    err_429 = AnthropicClaudeClient(
        api_key="sk-ant-test",
        model="claude-3-7-sonnet-latest",
        http_client=httpx.Client(
            base_url="https://api.anthropic.com",
            transport=httpx.MockTransport(lambda _req: httpx.Response(429, text="rate limited")),
        ),
    )
    with pytest.raises(XaiTransientError):
        err_429.research_company({"company_name": "SecureStack"})

    bad_json = AnthropicClaudeClient(
        api_key="sk-ant-test",
        model="claude-3-7-sonnet-latest",
        http_client=httpx.Client(
            base_url="https://api.anthropic.com",
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(
                    200,
                    json={"content": [{"type": "text", "text": "not valid json"}]},
                )
            ),
        ),
    )
    with pytest.raises(XaiValidationError):
        bad_json.research_company({"company_name": "SecureStack"})
