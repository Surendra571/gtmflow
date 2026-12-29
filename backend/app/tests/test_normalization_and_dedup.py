from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.database.models import Account
from app.modules.normalization.utils import (
    infer_department_and_seniority,
    normalize_country,
    normalize_employee_range,
    normalize_industry,
    normalize_job_title,
)
from app.tests.conftest import make_clerk_jwt


def test_extended_normalization_rules() -> None:
    assert normalize_country("usa") == "United States"
    assert normalize_country("UK") == "United Kingdom"
    assert normalize_country("deutschland") == "Germany"

    assert normalize_industry("b2b saas") == "B2B SaaS"
    assert normalize_industry("cyber security") == "Cybersecurity"
    assert normalize_industry("fintech") == "FinTech"

    assert normalize_employee_range(employee_count=120) == "50-250"
    assert normalize_employee_range(raw_range="51-200") == "50-250"
    assert normalize_employee_range(raw_range="1001+") == "1001+"

    assert normalize_job_title("vp of revenue ops") == "VP of revenue ops"
    assert normalize_job_title("dir. of marketing") == "Director of marketing"

    dept, sen = infer_department_and_seniority("VP of Revenue Operations")
    assert dept == "Revenue"
    assert sen == "VP"

    dept2, sen2 = infer_department_and_seniority("Chief Technology Officer")
    assert dept2 == "Engineering"
    assert sen2 == "C-Level"


def test_deduplication_exact_fuzzy_false_positives_and_merge_lifecycle(
    client_and_db: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = client_and_db
    token_a = make_clerk_jwt("dedup_a", "a@dedup.example", "Admin A")
    org_a = client.post(
        "/api/v1/organizations",
        json={"name": "Dedup Org A"},
        headers={"Authorization": f"Bearer {token_a}"},
    ).json()["id"]
    headers_a = {"Authorization": f"Bearer {token_a}", "X-Organization-Id": org_a}

    token_b = make_clerk_jwt("dedup_b", "b@dedup.example", "Admin B")
    org_b = client.post(
        "/api/v1/organizations",
        json={"name": "Dedup Org B"},
        headers={"Authorization": f"Bearer {token_b}"},
    ).json()["id"]
    headers_b = {"Authorization": f"Bearer {token_b}", "X-Organization-Id": org_b}

    # Create accounts in Org A:
    # 1) Northstar Logistics, Inc. (no domain yet)
    # 2) Northstar Logistix LLC (fuzzy match, no domain -> catches false negative)
    # 3) Zenith BioAnalytics (distinct -> must NOT false-positive match)
    a1 = client.post(
        "/api/v1/accounts",
        json={"name": "Northstar Logistics, Inc.", "industry": "Supply Chain SaaS"},
        headers=headers_a,
    ).json()
    a2 = client.post(
        "/api/v1/accounts",
        json={"name": "Northstar Logistix LLC", "hq_country": "United States"},
        headers=headers_a,
    ).json()
    a3 = client.post(
        "/api/v1/accounts",
        json={"name": "Zenith BioAnalytics", "domain": "zenithbio.example"},
        headers=headers_a,
    ).json()

    # Exact email match across two distinct accounts
    c_acc1 = client.post(
        "/api/v1/accounts",
        json={"name": "Alpha Systems", "domain": "alpha.example"},
        headers=headers_a,
    ).json()
    c_acc2 = client.post(
        "/api/v1/accounts",
        json={"name": "Beta Holdings", "domain": "beta.example"},
        headers=headers_a,
    ).json()
    cnt = client.post(
        "/api/v1/contacts",
        json={
            "first_name": "Shared",
            "email": "shared@alpha.example",
            "account_id": c_acc1["id"],
        },
        headers=headers_a,
    ).json()
    client.post(
        f"/api/v1/contacts/{cnt['id']}/accounts",
        json={"account_id": c_acc2["id"]},
        headers=headers_a,
    )

    # Create matching name in Org B -> must NEVER cross-tenant match Org A
    client.post(
        "/api/v1/accounts",
        json={"name": "Northstar Logistics, Inc."},
        headers=headers_b,
    )

    # Scan with high threshold (0.98) -> fuzzy pair NOT flagged, only exact_email flagged
    scan_strict = client.post(
        "/api/v1/deduplication/scan",
        json={"fuzzy_threshold": 0.98},
        headers=headers_a,
    )
    assert scan_strict.status_code == 200
    assert len(scan_strict.json()) == 1
    assert scan_strict.json()[0]["match_type"] == "exact_email"
    assert scan_strict.json()[0]["is_safe_exact"] is True

    # Scan with 0.82 threshold -> catches fuzzy Northstar pair, still excludes Zenith
    scan_fuzzy = client.post(
        "/api/v1/deduplication/scan",
        json={"fuzzy_threshold": 0.82},
        headers=headers_a,
    )
    assert scan_fuzzy.status_code == 200
    fuzzy_matches = scan_fuzzy.json()
    assert len(fuzzy_matches) == 1
    fuzzy_match = fuzzy_matches[0]
    assert fuzzy_match["match_type"] == "fuzzy_name"
    assert fuzzy_match["is_safe_exact"] is False
    assert fuzzy_match["status"] == "pending"

    # Ensure Zenith BioAnalytics was not falsely matched
    all_matches = client.get("/api/v1/deduplication/matches", headers=headers_a).json()
    matched_ids = {m["source_account_id"] for m in all_matches} | {
        m["matched_account_id"] for m in all_matches
    }
    assert a3["id"] not in matched_ids

    # Cross-tenant isolation: Org B cannot view or approve Org A's match
    assert (
        client.get(
            f"/api/v1/deduplication/matches/{fuzzy_match['id']}", headers=headers_b
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/deduplication/matches/{fuzzy_match['id']}/approve", headers=headers_b
        ).status_code
        == 404
    )

    # Merge Preview
    detail = client.get(
        f"/api/v1/deduplication/matches/{fuzzy_match['id']}",
        headers=headers_a,
    )
    assert detail.status_code == 200
    preview = detail.json()["merge_preview"]
    country_field = next(f for f in preview["fields"] if f["field"] == "hq_country")
    assert country_field["resulting_value"] == "United States"

    # Approve Merge -> preserves merged record via soft-delete & writes MergeHistory
    merged = client.post(
        f"/api/v1/deduplication/matches/{fuzzy_match['id']}/approve",
        json={},
        headers=headers_a,
    )
    assert merged.status_code == 200
    assert merged.json()["primary_account_id"] == a1["id"]

    with session_factory() as db:
        import uuid

        prim_db = db.get(Account, uuid.UUID(a1["id"]))
        sec_db = db.get(Account, uuid.UUID(a2["id"]))
        assert prim_db is not None and prim_db.hq_country == "United States"
        assert sec_db is not None and sec_db.deleted_at is not None

    # Merge History endpoint
    hist = client.get("/api/v1/deduplication/merge-history", headers=headers_a)
    assert hist.status_code == 200
    assert len(hist.json()) == 1

    # Reject Match on exact_email pair
    email_match_id = scan_strict.json()[0]["id"]
    rej = client.post(
        f"/api/v1/deduplication/matches/{email_match_id}/reject",
        headers=headers_a,
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "dismissed"
