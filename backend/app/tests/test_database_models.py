from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

import app.database.models  # noqa: F401
from app.database.base import Base
from app.database.models import (
    Account,
    AccountContact,
    AiResearch,
    AiResearchSource,
    ApprovalAction,
    ApprovalRequest,
    AutomationStep,
    AutomationWorkflow,
    Contact,
    CrmConnection,
    IcpProfile,
    Organization,
    OrganizationMembership,
    ScoringRule,
    UserProfile,
)

EXPECTED_TABLES = {
    "organizations",
    "organization_memberships",
    "user_profiles",
    "accounts",
    "contacts",
    "account_contacts",
    "import_batches",
    "import_rows",
    "enrichment_history",
    "deduplication_matches",
    "merge_history",
    "icp_profiles",
    "scoring_rules",
    "lead_scores",
    "buying_signals",
    "ai_research",
    "ai_research_sources",
    "ai_agent_runs",
    "approval_requests",
    "approval_actions",
    "crm_connections",
    "crm_field_mappings",
    "crm_sync_logs",
    "automation_workflows",
    "automation_steps",
    "automation_executions",
    "background_jobs",
    "webhook_events",
    "outbox_events",
    "audit_logs",
}


@pytest.fixture()
def db_session() -> Session:
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_conn, _conn_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = session_local()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_all_expected_tables_and_tenant_isolation_columns_exist() -> None:
    actual_tables = set(Base.metadata.tables.keys())
    assert EXPECTED_TABLES.issubset(actual_tables)

    global_tables = {"organizations", "user_profiles"}
    for table_name in EXPECTED_TABLES - global_tables:
        table = Base.metadata.tables[table_name]
        assert "organization_id" in table.c, f"{table_name} missing organization_id"
        assert table.c.organization_id.nullable is False, (
            f"{table_name}.organization_id must be NOT NULL"
        )


def test_crm_connection_never_defines_plaintext_token_columns() -> None:
    cols = set(CrmConnection.__table__.c.keys())
    assert "encrypted_credentials" in cols
    assert "access_token" not in cols
    assert "refresh_token" not in cols
    assert "api_key" not in cols


def test_relationships_unique_constraints_and_cascades(db_session: Session) -> None:
    org = Organization(name="Acme Corp", slug="acme-corp", is_demo=False)
    user = UserProfile(clerk_user_id="user_123", email="alex@acme.example", full_name="Alex Kim")
    db_session.add_all([org, user])
    db_session.flush()

    membership = OrganizationMembership(
        organization_id=org.id,
        user_profile_id=user.id,
        role="admin",
    )
    db_session.add(membership)
    db_session.flush()

    # Duplicate membership violates unique constraint
    dup_membership = OrganizationMembership(
        organization_id=org.id,
        user_profile_id=user.id,
        role="operator",
    )
    db_session.add(dup_membership)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # Re-create org + account + contact + scoring + AI + approval + automation
    org = Organization(name="Northstar", slug="northstar", is_demo=False)
    user = UserProfile(clerk_user_id="user_456", email="maya@northstar.example", full_name="Maya")
    db_session.add_all([org, user])
    db_session.flush()

    account = Account(
        organization_id=org.id,
        name="Northstar Logistics AI",
        normalized_name="northstar logistics",
        domain="northstar.example",
        normalized_domain="northstar.example",
    )
    contact = Contact(
        organization_id=org.id,
        first_name="Maya",
        last_name="Patel",
        email="maya@northstar.example",
        normalized_email="maya@northstar.example",
    )
    db_session.add_all([account, contact])
    db_session.flush()

    link = AccountContact(
        organization_id=org.id,
        account_id=account.id,
        contact_id=contact.id,
        is_primary=True,
    )
    icp = IcpProfile(organization_id=org.id, name="Core SaaS")
    db_session.add_all([link, icp])
    db_session.flush()

    rule = ScoringRule(
        organization_id=org.id,
        icp_profile_id=icp.id,
        name="Target Industry",
        rule_type="industry_in",
        config_json={"values": ["SaaS"]},
        weight=30,
    )
    research = AiResearch(
        organization_id=org.id,
        account_id=account.id,
        model_name="grok-3",
        prompt_version="v1",
        status="completed",
    )
    db_session.add_all([rule, research])
    db_session.flush()

    source = AiResearchSource(
        organization_id=org.id,
        ai_research_id=research.id,
        title="Careers",
        url="https://northstar.example/careers",
    )
    req = ApprovalRequest(
        organization_id=org.id,
        account_id=account.id,
        requested_by_user_id=user.id,
        status="approved",
    )
    db_session.add_all([source, req])
    db_session.flush()

    action = ApprovalAction(
        organization_id=org.id,
        approval_request_id=req.id,
        actor_user_id=user.id,
        action="approved",
        snapshot_json={"icp_score": 92, "decided_at": datetime.now(UTC).isoformat()},
    )
    wf = AutomationWorkflow(
        organization_id=org.id,
        name="Enrich Tier A",
        trigger_type="on_icp_tier_a",
    )
    db_session.add_all([action, wf])
    db_session.flush()

    step = AutomationStep(
        organization_id=org.id,
        workflow_id=wf.id,
        step_order=1,
        step_type="run_ai_research",
        config_json={"model": "grok-3"},
    )
    db_session.add(step)
    db_session.commit()

    assert len(account.account_contacts) == 1
    assert len(icp.scoring_rules) == 1
    assert len(research.sources) == 1
    assert len(req.actions) == 1
    assert len(wf.steps) == 1
