from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl


class ResearchBuyingSignal(BaseModel):
    signal_type: Literal[
        "hiring",
        "funding",
        "expansion",
        "tech_adoption",
        "leadership_change",
        "other",
    ]
    title: str = Field(min_length=1, max_length=255)
    summary: str = Field(min_length=1)
    confidence: Literal["high", "medium", "low"]
    evidence_snippet: str = Field(min_length=1)
    source_url: HttpUrl | None = None
    is_verified_fact: bool = False


class ResearchSourceItem(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    url: HttpUrl
    snippet: str | None = None
    source_type: str = Field(default="web", max_length=64)


class GrokCompanyResearchOutput(BaseModel):
    """Strict Pydantic schema validating every xAI Grok research response."""

    company_overview: str = Field(min_length=1)
    business_model: str = Field(min_length=1)
    target_customers: str = Field(min_length=1)
    likely_operational_challenges: list[str] = Field(default_factory=list)
    potential_pain_points: list[str] = Field(default_factory=list)
    buying_signals: list[ResearchBuyingSignal] = Field(default_factory=list)
    icp_alignment_explanation: str = Field(min_length=1)
    suggested_outreach_angle: str = Field(min_length=1)
    relevant_decision_maker_roles: list[str] = Field(default_factory=list)
    confidence_level: Literal["high", "medium", "low"]
    sources: list[ResearchSourceItem] = Field(default_factory=list)
    research_limitations: list[str] = Field(default_factory=list)


class ResearchTriggerResponse(BaseModel):
    job_id: str
    account_id: str
    status: str


class ResearchStatusResponse(BaseModel):
    account_id: str
    latest_research_id: str | None
    research_status: str
    job_status: str | None
    error_message: str | None
    updated_at: datetime | None


class ResearchHistoryItemResponse(BaseModel):
    id: str
    account_id: str
    model_name: str
    prompt_version: str
    status: str
    error_message: str | None
    created_at: datetime


class ResearchDetailResponse(BaseModel):
    id: str
    account_id: str
    account_name: str
    model_name: str
    prompt_version: str
    status: str
    error_message: str | None
    structured_output: GrokCompanyResearchOutput | None
    token_usage: dict[str, int] | None
    latency_ms: int | None
    created_at: datetime
