"""Tests for Celery hardening, idempotency, retries, dead-lettering, outbox, and job APIs."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.database.models import Organization, OutboxEvent
from app.modules.jobs.outbox import dispatch_outbox_events_sync, record_outbox_event
from app.modules.jobs.reliability import (
    calculate_backoff_with_jitter,
    enqueue_job,
    mark_job_completed,
    mark_job_dead_letter,
    mark_job_retrying,
    mark_job_running,
)
from app.tests.conftest import make_clerk_jwt
from app.workers.celery_app import celery_app


def _create_org_headers(client, label: str) -> tuple[dict[str, str], uuid.UUID]:
    tok = make_clerk_jwt(
        sub=f"user_jobs_{label}_{uuid.uuid4().hex[:6]}",
        email=f"{label}@jobstest.dev",
        full_name="Jobs Tester",
    )
    resp = client.post(
        "/api/v1/organizations",
        json={"name": f"Jobs Org {label}"},
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert resp.status_code == 201, resp.text
    org_id = resp.json()["id"]
    return {"Authorization": f"Bearer {tok}", "X-Organization-Id": org_id}, uuid.UUID(org_id)


def test_celery_hardened_configuration():
    assert celery_app.conf.task_acks_late is True
    assert celery_app.conf.task_reject_on_worker_lost is True
    assert celery_app.conf.worker_prefetch_multiplier == 1
    assert celery_app.conf.task_soft_time_limit == 120
    assert celery_app.conf.task_time_limit == 180
    assert "dispatch-outbox-every-30s" in celery_app.conf.beat_schedule
    assert "run-scheduled-automations-every-5m" in celery_app.conf.beat_schedule
    for mod in (
        "app.modules.ingestion.tasks",
        "app.modules.normalization.tasks",
        "app.modules.deduplication.tasks",
        "app.modules.enrichment.tasks",
        "app.modules.scoring.tasks",
        "app.modules.research.tasks",
        "app.modules.approvals.tasks",
        "app.modules.crm.tasks",
        "app.modules.automation.tasks",
        "app.modules.jobs.tasks",
    ):
        assert mod in celery_app.conf.include


def test_exponential_backoff_with_jitter_bounds():
    for attempt in range(1, 6):
        delay = calculate_backoff_with_jitter(attempt, base_seconds=2, max_seconds=300)
        assert 2.0 <= delay <= 300.0


def test_duplicate_task_protection_and_lifecycle_transitions(client_and_db):
    client, session_factory = client_and_db
    headers, org_id = _create_org_headers(client, "dup")

    dispatched: list[dict] = []

    def fake_dispatch(task_name, *, kwargs, task_id, headers):
        dispatched.append(
            {"task_name": task_name, "kwargs": kwargs, "task_id": task_id, "headers": headers}
        )

    target_id = uuid.uuid4()
    with session_factory() as db:
        job1, created1 = enqueue_job(
            db,
            organization_id=org_id,
            job_type="enrichment",
            task_name="enrichment.enrich_account",
            task_kwargs={"organization_id": str(org_id), "account_id": str(target_id)},
            target_type="account",
            target_id=target_id,
            idempotency_key=f"enrich:{target_id}",
            correlation_id="corr_test_123",
            dispatch_fn=fake_dispatch,
        )
        assert created1 is True
        assert len(dispatched) == 1

        # Second enqueue with same idempotency_key while active is deduplicated
        job2, created2 = enqueue_job(
            db,
            organization_id=org_id,
            job_type="enrichment",
            task_name="enrichment.enrich_account",
            task_kwargs={"organization_id": str(org_id), "account_id": str(target_id)},
            target_type="account",
            target_id=target_id,
            idempotency_key=f"enrich:{target_id}",
            dispatch_fn=fake_dispatch,
        )
        assert created2 is False
        assert job2.id == job1.id
        assert len(dispatched) == 1

        # Simulate transient failure -> retry -> worker restart recovery -> completion
        mark_job_running(db, job1.celery_task_id, attempt=1)
        mark_job_retrying(
            db,
            job1.celery_task_id,
            error_message="429 rate limited",
            attempt=1,
            max_retries=3,
            next_retry_delay=2.5,
        )
        db.refresh(job1)
        assert job1.status == "retrying"

        # Worker restart picks up late-acked task and completes it
        mark_job_running(db, job1.celery_task_id, attempt=2)
        mark_job_completed(db, job1.celery_task_id, result={"status": "enriched"})
        db.refresh(job1)
        assert job1.status == "completed"
        assert job1.progress == 100

    # Verify Job Status & Job Details APIs
    status_resp = client.get(f"/api/v1/jobs/{job1.id}/status", headers=headers)
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == "completed"
    assert status_resp.json()["correlation_id"] == "corr_test_123"

    detail_resp = client.get(f"/api/v1/jobs/{job1.id}", headers=headers)
    assert detail_resp.status_code == 200
    assert detail_resp.json()["idempotency_key"] == f"enrich:{target_id}"


def test_dead_letter_handling_and_manual_retry_api(client_and_db, monkeypatch):
    client, session_factory = client_and_db
    headers_a, org_a = _create_org_headers(client, "dl_a")
    headers_b, _ = _create_org_headers(client, "dl_b")

    dispatched: list[str] = []

    def fake_dispatch(task_name, *, kwargs, task_id, headers):
        dispatched.append(task_id)

    monkeypatch.setattr("app.workers.celery_app.celery_app.send_task", fake_dispatch)

    with session_factory() as db:
        job, _ = enqueue_job(
            db,
            organization_id=org_a,
            job_type="hubspot_sync",
            task_name="crm.sync_account",
            task_kwargs={"organization_id": str(org_a), "account_id": str(uuid.uuid4())},
            idempotency_key=f"sync:{uuid.uuid4()}",
            dispatch_fn=fake_dispatch,
        )
        mark_job_dead_letter(
            db,
            job.celery_task_id,
            error_message="HubSpot 400 Invalid property",
            failure_type="permanent_error",
            attempt=1,
            max_retries=4,
        )
        job_id = job.id

    # Cross-tenant isolation: Org B cannot read or retry Org A's job
    assert client.get(f"/api/v1/jobs/{job_id}", headers=headers_b).status_code == 404
    assert client.post(f"/api/v1/jobs/{job_id}/retry", headers=headers_b).status_code == 404

    # Org A can filter dead_letter jobs and inspect failure reason
    list_resp = client.get("/api/v1/jobs?status=dead_letter", headers=headers_a)
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1
    assert list_resp.json()["items"][0]["dead_letter"] is True
    assert "Invalid property" in list_resp.json()["items"][0]["error_message"]

    # Manual retry re-queues the dead-lettered job
    retry_resp = client.post(f"/api/v1/jobs/{job_id}/retry", headers=headers_a)
    assert retry_resp.status_code == 200, retry_resp.text
    assert retry_resp.json()["status"] == "queued"
    assert retry_resp.json()["dead_letter"] is False
    assert len(dispatched) == 2

    # Demo mode cannot retry
    with session_factory() as db:
        db.add(
            Organization(
                name="Demo Jobs Org",
                slug=f"demo-jobs-{uuid.uuid4().hex[:6]}",
                is_demo=True,
            )
        )
        db.commit()
    demo_retry = client.post(
        f"/api/v1/jobs/{job_id}/retry",
        headers={"X-Demo-Mode": "true"},
    )
    assert demo_retry.status_code == 403


def test_transactional_outbox_publish_retry_and_dead_letter(client_and_db):
    client, session_factory = client_and_db
    headers, org_id = _create_org_headers(client, "outbox")

    with session_factory() as db:
        ev_ok = record_outbox_event(
            db,
            organization_id=org_id,
            event_type="approval.granted",
            aggregate_type="account",
            aggregate_id=uuid.uuid4(),
            payload={"account_name": "Acme"},
            correlation_id="corr_outbox_1",
        )
        ev_fail = record_outbox_event(
            db,
            organization_id=org_id,
            event_type="crm.sync_failed",
            aggregate_type="account",
            aggregate_id=uuid.uuid4(),
            payload={"reason": "timeout"},
        )
        db.commit()

        def flaky_publisher(_db, event: OutboxEvent) -> None:
            if event.id == ev_fail.id:
                raise ConnectionError("Downstream broker unreachable")

        # First dispatch: ev_ok publishes, ev_fail retries
        res1 = dispatch_outbox_events_sync(db, max_retries=2, publisher=flaky_publisher)
        assert res1["published"] == 1
        assert res1["retried"] == 1
        assert res1["dead_lettered"] == 0

        # Second dispatch: ev_fail hits max_retries=2 -> dead_letter
        res2 = dispatch_outbox_events_sync(db, max_retries=2, publisher=flaky_publisher)
        assert res2["dead_lettered"] == 1

        ev_ok_db = db.scalar(select(OutboxEvent).where(OutboxEvent.id == ev_ok.id))
        ev_fail_db = db.scalar(select(OutboxEvent).where(OutboxEvent.id == ev_fail.id))
        assert ev_ok_db is not None and ev_ok_db.status == "published"
        assert ev_fail_db is not None and ev_fail_db.status == "dead_letter"

    outbox_resp = client.get("/api/v1/jobs/outbox", headers=headers)
    assert outbox_resp.status_code == 200
    assert len(outbox_resp.json()) == 2


def test_worker_health_endpoint(client_and_db):
    client, _ = client_and_db
    headers, _ = _create_org_headers(client, "health")
    resp = client.get("/api/v1/workers/health", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] in ("healthy", "degraded")
    assert "queue_counts" in body
    assert "outbox_pending" in body
