from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.database.models import Account, AccountContact, Contact, DeduplicationMatch, ImportBatch
from app.modules.ingestion.router import get_import_storage
from app.modules.ingestion.service import process_import_batch_sync
from app.modules.ingestion.storage import ImportStorageAdapter
from app.tests.conftest import make_clerk_jwt


def _setup_org(
    client: TestClient, sub: str, email: str, org_name: str
) -> tuple[dict[str, str], str]:
    token = make_clerk_jwt(sub, email, "User")
    org_id = client.post(
        "/api/v1/organizations",
        json={"name": org_name},
        headers={"Authorization": f"Bearer {token}"},
    ).json()["id"]
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": org_id}, org_id


def test_valid_combined_csv_import_and_idempotency(
    client_and_db: tuple[TestClient, sessionmaker[Session]],
    tmp_path: Path,
) -> None:
    client, session_factory = client_and_db
    headers, _ = _setup_org(client, "imp_u1", "u1@imp.example", "Import Org 1")

    csv_content = (
        b"company_name,domain,industry,employees,country,first_name,last_name,email,title\n"
        b"Northstar AI,https://www.northstar.example/,SaaS,120,US,Maya,Patel,"
        b"Maya@Northstar.example,VP\n"
        b"VerveCloud,vervecloud.example,Security,85,UK,Liam,OConnor,liam@vervecloud.example,CRO\n"
    )

    storage = ImportStorageAdapter(Settings(import_staging_dir=str(tmp_path)))
    client.app.dependency_overrides[get_import_storage] = lambda: storage  # type: ignore[attr-defined]

    up = client.post(
        "/api/v1/imports/upload",
        files={"file": ("prospects.csv", csv_content, "text/csv")},
        headers=headers,
    )
    assert up.status_code == 201
    up_data = up.json()
    assert up_data["total_rows"] == 2
    assert up_data["suggested_mapping"]["company_name"] == "company_name"
    batch_id = up_data["batch_id"]

    # Duplicate upload prevention -> 409
    dup_up = client.post(
        "/api/v1/imports/upload",
        files={"file": ("prospects.csv", csv_content, "text/csv")},
        headers=headers,
    )
    assert dup_up.status_code == 409
    assert dup_up.json()["error"]["code"] == "DUPLICATE_UPLOAD"

    # Confirm mapping (mock celery delay)
    with patch("app.modules.ingestion.router.process_import_batch_task") as mock_task:
        mock_task.delay.return_value = SimpleNamespace(id="celery-task-1")
        conf = client.post(
            f"/api/v1/imports/{batch_id}/confirm",
            json={
                "import_type": "combined",
                "column_mapping": up_data["suggested_mapping"],
                "duplicate_strategy": "skip",
            },
            headers=headers,
        )
        assert conf.status_code == 200
        assert mock_task.delay.call_count == 1

        # Repeated confirm request is idempotent -> does NOT re-enqueue
        conf2 = client.post(
            f"/api/v1/imports/{batch_id}/confirm",
            json={
                "import_type": "combined",
                "column_mapping": up_data["suggested_mapping"],
                "duplicate_strategy": "skip",
            },
            headers=headers,
        )
        assert conf2.status_code == 200
        assert mock_task.delay.call_count == 1

    # Execute worker service synchronously
    with session_factory() as db:
        batch = process_import_batch_sync(
            db, batch_id=ImportBatch.id.type.python_type(batch_id), storage=storage
        )  # type: ignore[arg-type]
        assert batch.status == "completed"
        assert batch.valid_rows == 2
        assert batch.error_rows == 0
        assert db.query(Account).count() == 2
        assert db.query(Contact).count() == 2
        assert db.query(AccountContact).count() == 2


def test_invalid_csv_missing_columns_and_large_file(
    client_and_db: tuple[TestClient, sessionmaker[Session]],
    tmp_path: Path,
) -> None:
    client, session_factory = client_and_db
    headers, _ = _setup_org(client, "imp_u2", "u2@imp.example", "Import Org 2")

    # Non-CSV file -> 400
    bad_ext = client.post(
        "/api/v1/imports/upload",
        files={"file": ("data.txt", b"a,b\n1,2", "text/plain")},
        headers=headers,
    )
    assert bad_ext.status_code == 400

    # Empty CSV -> 400
    empty_res = client.post(
        "/api/v1/imports/upload",
        files={"file": ("empty.csv", b"", "text/csv")},
        headers=headers,
    )
    assert empty_res.status_code == 400

    # File exceeds max size -> 413
    with patch("app.modules.ingestion.router.get_settings") as mock_settings:
        mock_settings.return_value = Settings(
            max_import_file_bytes=20, import_staging_dir=str(tmp_path)
        )
        big = client.post(
            "/api/v1/imports/upload",
            files={"file": ("big.csv", b"company_name\n" + b"A" * 50, "text/csv")},
            headers=headers,
        )
        assert big.status_code == 413

    # Missing required mapping -> 422
    up = client.post(
        "/api/v1/imports/upload",
        files={"file": ("ok.csv", b"col1,col2\nval1,val2\n", "text/csv")},
        headers=headers,
    )
    assert up.status_code == 201
    batch_id = up.json()["batch_id"]
    missing_map = client.post(
        f"/api/v1/imports/{batch_id}/confirm",
        json={"import_type": "accounts", "column_mapping": {"col1": "industry"}},
        headers=headers,
    )
    assert missing_map.status_code == 422

    # Large multi-chunk CSV (250 rows)
    rows = ["company_name,domain"] + [f"Company {i},company{i}.example" for i in range(250)]
    large_csv = "\n".join(rows).encode("utf-8")
    storage = ImportStorageAdapter(Settings(import_staging_dir=str(tmp_path)))
    client.app.dependency_overrides[get_import_storage] = lambda: storage  # type: ignore[attr-defined]
    up_large = client.post(
        "/api/v1/imports/upload",
        files={"file": ("large250.csv", large_csv, "text/csv")},
        headers=headers,
    )
    assert up_large.status_code == 201
    assert up_large.json()["total_rows"] == 250
    large_id = up_large.json()["batch_id"]

    with patch("app.modules.ingestion.router.process_import_batch_task") as mock_task:
        mock_task.delay.return_value = SimpleNamespace(id="celery-large")
        client.post(
            f"/api/v1/imports/{large_id}/confirm",
            json={
                "import_type": "accounts",
                "column_mapping": {"company_name": "company_name", "domain": "domain"},
                "duplicate_strategy": "skip",
            },
            headers=headers,
        )
    with session_factory() as db:
        import uuid

        b = process_import_batch_sync(db, uuid.UUID(large_id), storage=storage)
        assert b.status == "completed"
        assert b.valid_rows == 250


def test_partial_import_duplicates_error_report_and_cross_tenant(
    client_and_db: tuple[TestClient, sessionmaker[Session]],
    tmp_path: Path,
) -> None:
    client, session_factory = client_and_db
    headers_a, _ = _setup_org(client, "imp_a", "a@impa.example", "Org A")
    headers_b, _ = _setup_org(client, "imp_b", "b@impb.example", "Org B")

    storage = ImportStorageAdapter(Settings(import_staging_dir=str(tmp_path)))
    client.app.dependency_overrides[get_import_storage] = lambda: storage  # type: ignore[attr-defined]

    # Seed existing account in Org A
    client.post(
        "/api/v1/accounts",
        json={"name": "Existing Co", "domain": "existing.example"},
        headers=headers_a,
    )

    csv_partial = (
        b"company_name,domain,email\n"
        b"Fresh Co,fresh.example,fresh@fresh.example\n"
        b"Existing Dup,existing.example,new@existing.example\n"
        b"Bad Domain Co,not_a_domain,bad@ok.example\n"
    )

    up = client.post(
        "/api/v1/imports/upload",
        files={"file": ("partial.csv", csv_partial, "text/csv")},
        headers=headers_a,
    )
    assert up.status_code == 201
    batch_id = up.json()["batch_id"]

    with patch("app.modules.ingestion.router.process_import_batch_task") as mock_task:
        mock_task.delay.return_value = SimpleNamespace(id="celery-partial")
        client.post(
            f"/api/v1/imports/{batch_id}/confirm",
            json={
                "import_type": "combined",
                "column_mapping": {
                    "company_name": "company_name",
                    "domain": "domain",
                    "email": "contact_email",
                },
                "duplicate_strategy": "flag",
            },
            headers=headers_a,
        )

    with session_factory() as db:
        import uuid

        b = process_import_batch_sync(db, uuid.UUID(batch_id), storage=storage)
        assert b.status == "completed"
        assert b.valid_rows == 1
        assert b.duplicate_rows == 1
        assert b.error_rows == 1
        assert db.query(DeduplicationMatch).count() == 1

    # Downloadable error report
    err_csv = client.get(f"/api/v1/imports/{batch_id}/errors", headers=headers_a)
    assert err_csv.status_code == 200
    assert "Invalid company domain" in err_csv.text

    # Cross-tenant protection: Org B cannot view or download errors for Org A's batch
    assert client.get(f"/api/v1/imports/{batch_id}", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/imports/{batch_id}/errors", headers=headers_b).status_code == 404
