from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ScoringRuleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    rule_type: str = Field(min_length=1, max_length=64)
    config_json: dict[str, Any] = Field(default_factory=dict)
    weight: int = Field(ge=-100, le=100)
    is_enabled: bool = True


class ScoringRuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    config_json: dict[str, Any] | None = None
    weight: int | None = Field(default=None, ge=-100, le=100)
    is_enabled: bool | None = None


class ScoringRuleResponse(BaseModel):
    id: str
    icp_profile_id: str
    name: str
    rule_type: str
    config_json: dict[str, Any]
    weight: int
    is_enabled: bool


class IcpProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    is_active: bool = True
    seed_defaults: bool = True


class IcpProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    is_active: bool | None = None


class IcpProfileResponse(BaseModel):
    id: str
    organization_id: str
    name: str
    description: str | None
    is_active: bool
    rules: list[ScoringRuleResponse] = []


class RuleContributionResponse(BaseModel):
    rule_id: str
    rule_name: str
    rule_type: str
    enabled: bool
    matched: bool
    weight: int
    points_awarded: int
    reason: str


class LeadScoreResponse(BaseModel):
    id: str
    account_id: str
    icp_profile_id: str
    score: int
    tier: str
    category: str
    qualifies: bool
    raw_points: int
    max_possible_points: int
    contributions: list[RuleContributionResponse]
    calculated_at: datetime


class ScoreExplanationResponse(BaseModel):
    account_id: str
    account_name: str
    latest_score: LeadScoreResponse | None
    history: list[LeadScoreResponse]
