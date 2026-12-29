import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.modules.normalization.utils import (
    normalize_company_name,
    normalize_domain,
    normalize_phone,
    validate_and_normalize_email,
    validate_website_url,
)
from app.tests.conftest import make_clerk_jwt


def test_normalization_unit_rules() -> None:
    assert normalize_domain("https://www.Acme.com/about") == "acme.com"
    assert normalize_domain("sub.example.io") == "sub.example.io"
    with pytest.raises(ValueError):
        normalize_domain("not-a-domain")

    assert normalize_company_name("Acme Logistics, Inc.") == "acme logistics"
    assert validate_website_url("acme.com") == "https://acme.com"
    with pytest.raises(ValueError):
        validate_website_url("javascript:alert(1)")

    assert validate_and_normalize_email("  Maya.Patel@Acme.COM ") == "maya.patel@acme.com"
    with pytest.raises(ValueError):
        validate_and_normalize_email("bad-email")

    assert normalize_phone("+1 (415) 555-0199") == "+14155550199"
    with pytest.raises(ValueError):
        normalize_phone("123")


def test_accounts_crud_search_filters_pagination_and_duplicates(
    client_and_db: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = client_and_db
    token = make_clerk_jwt("clerk_acc_admin", "admin@acctest.example", "Admin")
    org_res = client.post(
        "/api/v1/organizations",
        json={"name": "Account Test Org"},
        headers={"Authorization": f"Bearer {token}"},
    )
    org_id = org_res.json()["id"]
    headers = {"Authorization": f"Bearer {token}", "X-Organization-Id": org_id}

    # Create accounts
    a1 = client.post(
        "/api/v1/accounts",
        json={
            "name": "Northstar Logistics, Inc.",
            "domain": "https://www.Northstar.example/home",
            "website_url": "northstar.example",
            "industry": "Supply Chain SaaS",
            "employee_count": 200,
            "hq_country": "United States",
            "icp_score": 92,
            "icp_tier": "A",
            "qualification_status": "qualified",
        },
        headers=headers,
    )
    assert a1.status_code == 201
    acc1 = a1.json()
    assert acc1["normalized_domain"] == "northstar.example"
    assert acc1["employee_range"] == "50-250"

    # Duplicate domain -> 409
    dup = client.post(
        "/api/v1/accounts",
        json={"name": "Northstar Duplicate", "domain": "northstar.example"},
        headers=headers,
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "DUPLICATE_ACCOUNT_DOMAIN"

    # Second account for filtering/sorting
    a2 = client.post(
        "/api/v1/accounts",
        json={
            "name": "Helios Freight",
            "domain": "helios.example",
            "industry": "Transportation",
            "employee_count": 620,
            "hq_country": "Germany",
            "icp_score": 68,
            "icp_tier": "B",
            "qualification_status": "unqualified",
        },
        headers=headers,
    )
    assert a2.status_code == 201

    # Search & filter by industry, country, employee_range, min_icp_score, qualification_status
    filtered = client.get(
        "/api/v1/accounts",
        params={
            "search": "north",
            "industry": "Supply Chain SaaS",
            "country": "United States",
            "employee_range": "50-250",
            "min_icp_score": 80,
            "qualification_status": "qualified",
            "sort_by": "icp_score",
            "sort_order": "desc",
            "page": 1,
            "page_size": 10,
        },
        headers=headers,
    )
    assert filtered.status_code == 200
    body = filtered.json()
    assert body["total"] == 1
    assert body["total_pages"] == 1
    assert body["items"][0]["id"] == acc1["id"]

    # Get details, Update, and Archive
    assert client.get(f"/api/v1/accounts/{acc1['id']}", headers=headers).status_code == 200

    upd = client.patch(
        f"/api/v1/accounts/{acc1['id']}",
        json={"hq_city": "Austin", "qualification_status": "approved"},
        headers=headers,
    )
    assert upd.status_code == 200
    assert upd.json()["hq_city"] == "Austin"

    arch = client.delete(f"/api/v1/accounts/{acc1['id']}", headers=headers)
    assert arch.status_code == 204
    assert client.get(f"/api/v1/accounts/{acc1['id']}", headers=headers).status_code == 404


def test_contacts_crud_search_filters_and_account_association(
    client_and_db: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = client_and_db
    token = make_clerk_jwt("clerk_cnt_admin", "admin@cnttest.example", "Admin")
    org_id = client.post(
        "/api/v1/organizations",
        json={"name": "Contact Test Org"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()["id"]
    headers = {"Authorization": f"Bearer {token}", "X-Organization-Id": org_id}

    acc_id = client.post(
        "/api/v1/accounts",
        json={"name": "VerveCloud Security", "domain": "vervecloud.example"},
        headers=headers,
    ).json()["id"]

    # Invalid email -> 422
    bad = client.post(
        "/api/v1/contacts",
        json={"first_name": "Bad", "email": "not-an-email"},
        headers=headers,
    )
    assert bad.status_code == 422

    # Create contact & associate with account
    c1 = client.post(
        "/api/v1/contacts",
        json={
            "first_name": "Maya",
            "last_name": "Patel",
            "email": "Maya.Patel@VerveCloud.example",
            "title": "VP of Revenue Operations",
            "department": "Revenue",
            "seniority": "VP",
            "phone": "+1 (415) 555-0199",
            "account_id": acc_id,
            "is_primary": True,
        },
        headers=headers,
    )
    assert c1.status_code == 201
    contact = c1.json()
    assert contact["normalized_email"] == "maya.patel@vervecloud.example"
    assert contact["phone"] == "+14155550199"
    assert contact["account_name"] == "VerveCloud Security"

    # Duplicate email -> 409
    dup = client.post(
        "/api/v1/contacts",
        json={"first_name": "Dup", "email": "maya.patel@vervecloud.example"},
        headers=headers,
    )
    assert dup.status_code == 409

    # Search by title & filter by seniority/department
    res = client.get(
        "/api/v1/contacts",
        params={"search": "Revenue Operations", "seniority": "VP", "department": "Revenue"},
        headers=headers,
    )
    assert res.status_code == 200
    assert res.json()["total"] == 1

    # Update & Archive
    upd = client.patch(
        f"/api/v1/contacts/{contact['id']}",
        json={"title": "SVP Revenue"},
        headers=headers,
    )
    assert upd.status_code == 200
    assert upd.json()["title"] == "SVP Revenue"

    arch = client.delete(f"/api/v1/contacts/{contact['id']}", headers=headers)
    assert arch.status_code == 204
    assert client.get(f"/api/v1/contacts/{contact['id']}", headers=headers).status_code == 404
