from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.modules.scoring.engine import (
    AccountScoringInput,
    default_scoring_rules,
    evaluate_account_deterministically,
    score_to_category,
)
from app.tests.conftest import make_clerk_jwt


def test_score_category_boundaries() -> None:
    assert score_to_category(100) == ("A", "High Priority")
    assert score_to_category(80) == ("A", "High Priority")
    assert score_to_category(79) == ("B", "Qualified")
    assert score_to_category(60) == ("B", "Qualified")
    assert score_to_category(59) == ("C", "Needs Review")
    assert score_to_category(40) == ("C", "Needs Review")
    assert score_to_category(39) == ("D", "Low Fit")
    assert score_to_category(0) == ("D", "Low Fit")


def test_missing_fields_disabled_rules_and_consistency() -> None:
    rules = default_scoring_rules()

    # Account missing all fields + invalid domain -> negative penalty clamped to 0
    empty_acc = AccountScoringInput(
        name="Missing Fields Co",
        domain=None,
        normalized_domain=None,
        industry=None,
        employee_count=None,
        employee_range=None,
        hq_country=None,
        technologies=[],
        has_hiring_signal=False,
        has_funding_or_expansion_signal=False,
        contact_seniorities=[],
    )
    res_empty = evaluate_account_deterministically(empty_acc, rules)
    assert res_empty.score == 0
    assert res_empty.category == "Low Fit"
    assert res_empty.qualifies is False
    penalty = next(c for c in res_empty.contributions if c.rule_type == "invalid_domain")
    assert penalty.points_awarded == -20

    # Full-fit account -> 100 High Priority & deterministic consistency
    full_acc = AccountScoringInput(
        name="Perfect Fit Co",
        domain="perfect.example",
        normalized_domain="perfect.example",
        industry="B2B SaaS",
        employee_count=200,
        employee_range="50-250",
        hq_country="United States",
        technologies=["HubSpot"],
        has_hiring_signal=True,
        has_funding_or_expansion_signal=True,
        contact_seniorities=["VP"],
    )
    r1 = evaluate_account_deterministically(full_acc, rules)
    r2 = evaluate_account_deterministically(full_acc, rules)
    assert r1.score == 100
    assert r1.category == "High Priority"
    assert r1.qualifies is True
    assert r1 == r2

    # Disabling a rule excludes its weight from max_possible_points and awards 0
    rules_disabled = [dict(r) for r in rules]
    rules_disabled[0]["is_enabled"] = False
    r_disabled = evaluate_account_deterministically(full_acc, rules_disabled)
    disabled_eval = next(c for c in r_disabled.contributions if c.rule_type == "industry_match")
    assert disabled_eval.enabled is False
    assert disabled_eval.points_awarded == 0
    assert r_disabled.score == 100


def test_scoring_api_multiple_profiles_history_and_recalculation(
    client_and_db: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = client_and_db
    token = make_clerk_jwt("sc_admin", "admin@scoring.example", "Admin")
    org_id = client.post(
        "/api/v1/organizations",
        json={"name": "Scoring Org"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()["id"]
    headers = {"Authorization": f"Bearer {token}", "X-Organization-Id": org_id}

    # Create two ICP profiles
    p1 = client.post(
        "/api/v1/scoring/profiles",
        json={"name": "Core Mid-Market", "is_active": True, "seed_defaults": True},
        headers=headers,
    ).json()
    p2 = client.post(
        "/api/v1/scoring/profiles",
        json={"name": "Enterprise Beta", "is_active": False, "seed_defaults": True},
        headers=headers,
    ).json()
    assert len(p1["rules"]) == 8
    assert len(client.get("/api/v1/scoring/profiles", headers=headers).json()) == 2

    # Create account & evaluate
    acc = client.post(
        "/api/v1/accounts",
        json={
            "name": "Northstar SaaS",
            "domain": "northstar.example",
            "industry": "B2B SaaS",
            "employee_count": 200,
            "hq_country": "United States",
        },
        headers=headers,
    ).json()

    eval1 = client.post(f"/api/v1/scoring/accounts/{acc['id']}/evaluate", headers=headers)
    assert eval1.status_code == 200
    score1 = eval1.json()["score"]
    assert score1 > 0

    # Update account -> auto-recalculates & adds to score history
    client.patch(
        f"/api/v1/accounts/{acc['id']}",
        json={"hq_country": "Brazil"},
        headers=headers,
    )

    exp = client.get(f"/api/v1/scoring/accounts/{acc['id']}/explanation", headers=headers)
    assert exp.status_code == 200
    exp_data = exp.json()
    assert len(exp_data["history"]) >= 2
    assert exp_data["latest_score"]["score"] < score1

    # Recalculate using second profile
    recalc = client.post(f"/api/v1/scoring/profiles/{p2['id']}/recalculate", headers=headers)
    assert recalc.status_code == 200
    assert recalc.json()["recalculated_count"] == 1
