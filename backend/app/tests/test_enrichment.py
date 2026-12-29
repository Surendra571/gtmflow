import uuid
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.database.models import Account, Contact
from app.modules.enrichment.provider import (
    DevMockEnrichmentProvider,
    EnrichmentTransientError,
)
from app.modules.enrichment.service import ProviderRateLimiter, enrich_account_sync
from app.tests.conftest import make_clerk_jwt


def test_dev_mock_provider_does_not_invent_unknown_company_data() -> None:
    provider = DevMockEnrichmentProvider()
    res = provider.enrich_company(name="Unknown Co", domain="unknown-real-co.com", website_url=None)
    assert res.industry.provenance == "unavailable"
    assert res.industry.value is None
    assert res.funding_info.provenance == "unavailable"


def test_enrichment_preserves_original_data_stores_provenance_and_caches(
    client_and_db: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = client_and_db
    token = make_clerk_jwt("enr_u1", "u1@enr.example", "Enrich Admin")
    org_id = client.post(
        "/api/v1/organizations",
        json={"name": "Enrich Org"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()["id"]
    headers = {"Authorization": f"Bearer {token}", "X-Organization-Id": org_id}

    # Create account with existing imported industry (must be preserved!)
    acc = client.post(
        "/api/v1/accounts",
        json={
            "name": "Northstar Dev",
            "domain": "northstar.example",
            "industry": "Custom Imported Logistics",
        },
        headers=headers,
    ).json()

    # Link a contact
    cnt = client.post(
        "/api/v1/contacts",
        json={
            "first_name": "Maya",
            "last_name": "Patel",
            "email": "maya@northstar.example",
            "account_id": acc["id"],
        },
        headers=headers,
    ).json()

    # Trigger endpoint queues background job
    with patch("app.modules.enrichment.router.enrich_account_task") as mock_task:
        mock_task.delay.return_value = SimpleNamespace(id="cel-enr-1")
        trig = client.post(f"/api/v1/enrichment/accounts/{acc['id']}", headers=headers)
        assert trig.status_code == 202
        assert trig.json()["status"] == "queued"

    # Run synchronous enrichment service
    limiter = ProviderRateLimiter(max_per_minute=10)
    with session_factory() as db:
        h1 = enrich_account_sync(
            db,
            organization_id=uuid.UUID(org_id),
            account_id=uuid.UUID(acc["id"]),
            rate_limiter=limiter,
        )
        assert h1.status == "completed"
        assert h1.provider == "dev_mock_enrichment"
        assert h1.enriched_fields_json["employee_count"]["provenance"] == "verified"
        assert h1.enriched_fields_json["description"]["provenance"] == "inferred"
        assert h1.enriched_fields_json["funding_info"]["provenance"] == "unavailable"

        acc_db = db.get(Account, uuid.UUID(acc["id"]))
        assert acc_db is not None
        # Original imported industry preserved!
        assert acc_db.industry == "Custom Imported Logistics"
        assert acc_db.metadata_json["original_imported"]["industry"] == "Custom Imported Logistics"
        assert acc_db.employee_count == 180
        assert acc_db.enrichment_status == "completed"

        cnt_db = db.get(Contact, uuid.UUID(cnt["id"]))
        assert cnt_db is not None
        assert cnt_db.title == "VP of Revenue Operations"
        assert cnt_db.linkedin_url is not None

        # Second call within TTL hits cache (returns same EnrichmentHistory id)
        h2 = enrich_account_sync(
            db,
            organization_id=uuid.UUID(org_id),
            account_id=uuid.UUID(acc["id"]),
            rate_limiter=limiter,
        )
        assert h2.id == h1.id

    # History and Activity endpoints return provenance & timeline events
    hist_res = client.get(f"/api/v1/enrichment/accounts/{acc['id']}/history", headers=headers)
    assert hist_res.status_code == 200
    assert len(hist_res.json()) == 1

    act_res = client.get("/api/v1/enrichment/activity", headers=headers)
    assert act_res.status_code == 200
    assert any(e["action"] == "account.enrichment_completed" for e in act_res.json())


def test_rate_limiter_raises_transient_error() -> None:
    limiter = ProviderRateLimiter(max_per_minute=2)
    limiter.check_and_record("dev_mock")
    limiter.check_and_record("dev_mock")
    with pytest.raises(EnrichmentTransientError):
        limiter.check_and_record("dev_mock")
