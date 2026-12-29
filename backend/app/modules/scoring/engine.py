from dataclasses import dataclass
from typing import Any

from app.modules.normalization.utils import normalize_domain


@dataclass(frozen=True)
class RuleEvaluation:
    rule_id: str
    rule_name: str
    rule_type: str
    enabled: bool
    matched: bool
    weight: int
    points_awarded: int
    reason: str


@dataclass(frozen=True)
class AccountScoringInput:
    name: str
    domain: str | None
    normalized_domain: str | None
    industry: str | None
    employee_count: int | None
    employee_range: str | None
    hq_country: str | None
    technologies: list[str]
    has_hiring_signal: bool
    has_funding_or_expansion_signal: bool
    contact_seniorities: list[str]


@dataclass(frozen=True)
class ScoringResult:
    score: int
    tier: str
    category: str
    qualifies: bool
    raw_points: int
    max_possible_points: int
    contributions: list[RuleEvaluation]


def score_to_category(score: int) -> tuple[str, str]:
    """Map normalized 0-100 score to (tier, category)."""
    if score >= 80:
        return "A", "High Priority"
    if score >= 60:
        return "B", "Qualified"
    if score >= 40:
        return "C", "Needs Review"
    return "D", "Low Fit"


def default_scoring_rules() -> list[dict[str, Any]]:
    """Return the default deterministic ICP scoring ruleset."""
    return [
        {
            "name": "Industry Match",
            "rule_type": "industry_match",
            "weight": 20,
            "is_enabled": True,
            "config_json": {
                "industries": [
                    "B2B SaaS",
                    "Cybersecurity",
                    "DevOps & DevTools",
                    "Supply Chain & Logistics",
                    "FinTech",
                ]
            },
        },
        {
            "name": "Employee Range Match",
            "rule_type": "employee_range_match",
            "weight": 15,
            "is_enabled": True,
            "config_json": {"min": 50, "max": 500},
        },
        {
            "name": "Geography Match",
            "rule_type": "geography_match",
            "weight": 10,
            "is_enabled": True,
            "config_json": {"countries": ["United States", "Canada", "United Kingdom", "Germany"]},
        },
        {
            "name": "Technology Match",
            "rule_type": "technology_match",
            "weight": 15,
            "is_enabled": True,
            "config_json": {"technologies": ["HubSpot", "Salesforce", "PostgreSQL"]},
        },
        {
            "name": "Hiring Signal",
            "rule_type": "hiring_signal",
            "weight": 10,
            "is_enabled": True,
            "config_json": {},
        },
        {
            "name": "Funding or Expansion Signal",
            "rule_type": "funding_or_expansion_signal",
            "weight": 15,
            "is_enabled": True,
            "config_json": {},
        },
        {
            "name": "Decision-Maker Contact",
            "rule_type": "decision_maker_contact",
            "weight": 10,
            "is_enabled": True,
            "config_json": {"seniorities": ["C-Level", "VP", "Director"]},
        },
        {
            "name": "Invalid Domain Penalty",
            "rule_type": "invalid_domain",
            "weight": -20,
            "is_enabled": True,
            "config_json": {},
        },
    ]


def evaluate_rule(
    *,
    rule_id: str,
    rule_name: str,
    rule_type: str,
    weight: int,
    is_enabled: bool,
    config_json: dict[str, Any],
    account: AccountScoringInput,
) -> RuleEvaluation:
    """Deterministically evaluate a single ICP scoring rule."""
    if not is_enabled:
        return RuleEvaluation(
            rule_id=rule_id,
            rule_name=rule_name,
            rule_type=rule_type,
            enabled=False,
            matched=False,
            weight=weight,
            points_awarded=0,
            reason="Rule is disabled.",
        )

    matched = False
    reason = "Condition not met."

    if rule_type == "industry_match":
        targets = {str(x).strip().lower() for x in config_json.get("industries", [])}
        actual = (account.industry or "").strip().lower()
        if actual and actual in targets:
            matched = True
            reason = f"Industry '{account.industry}' matches target list."
        else:
            reason = f"Industry '{account.industry or 'missing'}' not in target industries."

    elif rule_type == "employee_range_match":
        min_emp = int(config_json.get("min", 50))
        max_emp = int(config_json.get("max", 500))
        if account.employee_count is not None and min_emp <= account.employee_count <= max_emp:
            matched = True
            reason = f"Employee count {account.employee_count} is within {min_emp}-{max_emp}."
        else:
            reason = f"Employee count '{account.employee_count}' outside {min_emp}-{max_emp}."

    elif rule_type == "geography_match":
        targets = {str(x).strip().lower() for x in config_json.get("countries", [])}
        actual = (account.hq_country or "").strip().lower()
        if actual and actual in targets:
            matched = True
            reason = f"Country '{account.hq_country}' matches target geographies."
        else:
            reason = f"Country '{account.hq_country or 'missing'}' not in target geographies."

    elif rule_type == "technology_match":
        targets = {str(x).strip().lower() for x in config_json.get("technologies", [])}
        actual = {t.strip().lower() for t in account.technologies}
        overlap = targets & actual
        if overlap:
            matched = True
            reason = f"Detected matching technologies: {', '.join(sorted(overlap))}."
        else:
            reason = "No target technologies detected."

    elif rule_type == "hiring_signal":
        if account.has_hiring_signal:
            matched = True
            reason = "Active hiring indicator or buying signal detected."
        else:
            reason = "No hiring signal detected."

    elif rule_type == "funding_or_expansion_signal":
        if account.has_funding_or_expansion_signal:
            matched = True
            reason = "Funding or expansion signal detected."
        else:
            reason = "No funding or expansion signal detected."

    elif rule_type == "decision_maker_contact":
        targets = {
            str(x).strip().lower()
            for x in config_json.get("seniorities", ["C-Level", "VP", "Director"])
        }
        actual = {s.strip().lower() for s in account.contact_seniorities}
        if targets & actual:
            matched = True
            reason = "Decision-maker contact linked to account."
        else:
            reason = "No decision-maker contact linked."

    elif rule_type == "invalid_domain":
        domain_val = account.normalized_domain or account.domain
        is_valid = False
        if domain_val:
            try:
                is_valid = normalize_domain(domain_val) is not None
            except ValueError:
                is_valid = False
        if not is_valid:
            matched = True
            reason = "Account domain is missing or invalid."
        else:
            reason = f"Domain '{domain_val}' is valid."

    points = weight if matched else 0
    return RuleEvaluation(
        rule_id=rule_id,
        rule_name=rule_name,
        rule_type=rule_type,
        enabled=True,
        matched=matched,
        weight=weight,
        points_awarded=points,
        reason=reason,
    )


def evaluate_account_deterministically(
    account: AccountScoringInput,
    rules: list[dict[str, Any]],
) -> ScoringResult:
    """Evaluate all rules deterministically and normalize score to 0-100."""
    evaluations: list[RuleEvaluation] = []
    max_positive = 0
    raw_points = 0

    for idx, r in enumerate(rules):
        is_enabled = bool(r.get("is_enabled", True))
        weight = int(r.get("weight", 0))
        if is_enabled and weight > 0:
            max_positive += weight

        ev = evaluate_rule(
            rule_id=str(r.get("id", f"rule-{idx}")),
            rule_name=str(r.get("name", r.get("rule_type", "rule"))),
            rule_type=str(r.get("rule_type", "")),
            weight=weight,
            is_enabled=is_enabled,
            config_json=dict(r.get("config_json") or {}),
            account=account,
        )
        evaluations.append(ev)
        raw_points += ev.points_awarded

    normalized = round((raw_points / max_positive) * 100) if max_positive > 0 else 0
    final_score = max(0, min(100, normalized))
    tier, category = score_to_category(final_score)

    return ScoringResult(
        score=final_score,
        tier=tier,
        category=category,
        qualifies=final_score >= 60,
        raw_points=raw_points,
        max_possible_points=max_positive,
        contributions=evaluations,
    )
