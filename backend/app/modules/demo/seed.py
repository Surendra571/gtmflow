"""Idempotent, isolated public demo seeding across five fictional businesses."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.database.models import (
    Account,
    AccountContact,
    ActivityEvent,
    AiAgentRun,
    AiResearch,
    AiResearchSource,
    ApprovalAction,
    ApprovalRequest,
    AutomationExecution,
    AutomationStep,
    AutomationWorkflow,
    BackgroundJob,
    BuyingSignal,
    Contact,
    CrmConnection,
    CrmFieldMapping,
    CrmSyncLog,
    IcpProfile,
    LeadScore,
    Organization,
    ScoringRule,
    UserProfile,
)

DEMO_NAMESPACE = uuid.UUID("a4a1c192-3b65-4e97-9b81-2f4c8300de00")
DEMO_ORG_SLUG = "gtmflow-public-demo"

FIVE_FICTIONAL_BUSINESSES: list[dict] = [
    {
        "key": "securestack",
        "name": "SecureStack Technologies",
        "domain": "securestack-demo.example",
        "industry": "Cybersecurity SaaS",
        "employee_count": 250,
        "employee_range": "201-500",
        "country": "United States",
        "city": "Austin",
        "icp_score": 94,
        "icp_tier": "A",
        "approval_status": "approved",
        "sync_status": "synced",
        "description": (
            "[Fictional Demo] Cloud-native zero-trust workload protection platform "
            "serving mid-market DevSecOps teams."
        ),
        "signals": [
            ("hiring", "Hiring VP of Revenue Operations", "high"),
            ("expansion", "Opened EMEA Sales Hub in Dublin", "high"),
            ("technology", "Adopted HubSpot Enterprise + Snowflake", "medium"),
            ("funding", "Simulated Series B Expansion Announcement", "high"),
            ("intent", "Evaluating GTM Pipeline Automation Tools", "medium"),
        ],
    },
    {
        "key": "finedge",
        "name": "FinEdge Solutions",
        "domain": "finedge-demo.example",
        "industry": "FinTech",
        "employee_count": 120,
        "employee_range": "51-200",
        "country": "United Kingdom",
        "city": "London",
        "icp_score": 87,
        "icp_tier": "A",
        "approval_status": "pending_review",
        "sync_status": "not_synced",
        "description": (
            "[Fictional Demo] B2B treasury and cross-border payment orchestration "
            "platform for European SaaS finance teams."
        ),
        "signals": [
            ("hiring", "Hiring Enterprise Account Executives (London)", "high"),
            ("compliance", "Published PSD2 Automated Ledger Upgrade", "medium"),
            ("technology", "Migrating RevOps Stack to HubSpot", "high"),
            ("expansion", "Launched DACH Commercial Payments Corridor", "medium"),
            ("intent", "Comparing Automated Lead Scoring Platforms", "medium"),
        ],
    },
    {
        "key": "cloudbridge",
        "name": "CloudBridge Systems",
        "domain": "cloudbridge-demo.example",
        "industry": "Cloud Infrastructure",
        "employee_count": 400,
        "employee_range": "201-500",
        "country": "United States",
        "city": "Seattle",
        "icp_score": 91,
        "icp_tier": "A",
        "approval_status": "approved",
        "sync_status": "synced",
        "description": (
            "[Fictional Demo] Multi-cloud Kubernetes networking and FinOps telemetry "
            "fabric for distributed engineering organizations."
        ),
        "signals": [
            ("hiring", "Recruiting Director of GTM Systems", "high"),
            ("technology", "Integrating Kubernetes Telemetry with CRM", "high"),
            ("expansion", "Announced APAC Partner Channel Program", "medium"),
            ("funding", "Simulated Growth Equity Milestone", "medium"),
            ("intent", "High Inbound Demo Interest in AI Research", "high"),
        ],
    },
    {
        "key": "talentorbit",
        "name": "TalentOrbit",
        "domain": "talentorbit-demo.example",
        "industry": "HR Technology",
        "employee_count": 80,
        "employee_range": "51-200",
        "country": "Canada",
        "city": "Toronto",
        "icp_score": 74,
        "icp_tier": "B",
        "approval_status": "pending_review",
        "sync_status": "not_synced",
        "description": (
            "[Fictional Demo] Skills-based workforce planning and structured "
            "interviewing SaaS for scaling technology companies."
        ),
        "signals": [
            ("hiring", "Hiring First Dedicated Sales Operations Lead", "medium"),
            ("technology", "Evaluating Outbound Enrichment Workflows", "medium"),
            ("expansion", "Expanded US Mid-Market Go-To-Market Team", "medium"),
            ("product", "Released AI Interview Scorecard Module", "low"),
            ("intent", "Researching CRM Deduplication Best Practices", "medium"),
        ],
    },
    {
        "key": "growthpilot",
        "name": "GrowthPilot Analytics",
        "domain": "growthpilot-demo.example",
        "industry": "Business Intelligence",
        "employee_count": 180,
        "employee_range": "51-200",
        "country": "Germany",
        "city": "Berlin",
        "icp_score": 82,
        "icp_tier": "A",
        "approval_status": "changes_requested",
        "sync_status": "failed",
        "description": (
            "[Fictional Demo] Self-serve revenue cohort and product-led growth "
            "analytics workspace for B2B SaaS operators."
        ),
        "signals": [
            ("hiring", "Hiring Head of Demand Generation", "high"),
            ("technology", "Connected Warehouse Metrics to HubSpot", "high"),
            ("expansion", "Opened North American Commercial Office", "medium"),
            ("intent", "Active Evaluation of Human-Gated CRM Sync", "high"),
            ("product", "Launched Warehouse-Native Attribution", "medium"),
        ],
    },
]

CONTACT_ROLES: list[tuple[str, str, str, str]] = [
    ("VP of Revenue Operations", "RevOps", "VP", "Elena Rostova"),
    ("Chief Revenue Officer", "Executive", "C-Level", "Marcus Vance"),
    ("Director of Sales Operations", "RevOps", "Director", "Priya Nair"),
    ("Head of Demand Generation", "Marketing", "Director", "Lucas Meyer"),
    ("Enterprise Account Executive", "Sales", "IC", "Hannah Sterling"),
    ("VP of Engineering", "Engineering", "VP", "Devon Brooks"),
    ("Head of Business Systems", "IT", "Manager", "Sofia Lindqvist"),
    ("GTM Strategy Lead", "RevOps", "Manager", "Noah Takahashi"),
    ("SDR Team Lead", "Sales", "Manager", "Claire Dubois"),
]


def _demo_uuid(key: str) -> uuid.UUID:
    return uuid.uuid5(DEMO_NAMESPACE, key)


def _clear_demo_org_data(db: Session, demo_org_id: uuid.UUID) -> None:
    """Delete all tenant-owned records strictly inside the isolated demo organization."""
    for model in (
        ApprovalAction,
        ApprovalRequest,
        AiResearchSource,
        AiResearch,
        AiAgentRun,
        BuyingSignal,
        LeadScore,
        ScoringRule,
        IcpProfile,
        AutomationExecution,
        AutomationStep,
        AutomationWorkflow,
        CrmSyncLog,
        CrmFieldMapping,
        CrmConnection,
        ActivityEvent,
        BackgroundJob,
        AccountContact,
        Contact,
        Account,
    ):
        db.execute(delete(model).where(model.organization_id == demo_org_id))
    db.flush()


def seed_demo_environment(db: Session, *, reset: bool = False) -> dict[str, int]:
    """Idempotently seed the isolated public demo environment (~270 fictional records)."""
    now = datetime.now(UTC)

    demo_org = db.scalar(select(Organization).where(Organization.slug == DEMO_ORG_SLUG))
    if demo_org is None:
        demo_org = Organization(
            id=_demo_uuid("org:public-demo"),
            name="GTMFlow Public Demo (Fictional)",
            slug=DEMO_ORG_SLUG,
            is_demo=True,
        )
        db.add(demo_org)
        db.flush()

    if reset:
        _clear_demo_org_data(db, demo_org.id)

    demo_reviewer = db.scalar(
        select(UserProfile).where(UserProfile.clerk_user_id == "demo_fictional_reviewer")
    )
    if demo_reviewer is None:
        demo_reviewer = UserProfile(
            id=_demo_uuid("user:demo-reviewer"),
            clerk_user_id="demo_fictional_reviewer",
            email="reviewer@demo-fictional.example",
            full_name="Demo Reviewer (Fictional)",
        )
        db.add(demo_reviewer)
        db.flush()

    # Return early if already seeded and not resetting
    existing_accounts = list(
        db.scalars(select(Account).where(Account.organization_id == demo_org.id)).all()
    )
    if existing_accounts and not reset:
        return {"already_seeded": 1, "accounts": len(existing_accounts)}

    # 1. ICP Profiles + Scoring Rules
    icp_primary = IcpProfile(
        id=_demo_uuid("icp:b2b-saas-midmarket"),
        organization_id=demo_org.id,
        name="B2B SaaS Mid-Market ICP (Fictional Demo)",
        description="Deterministic ruleset for 50–500 employee B2B software companies.",
        is_active=True,
    )
    icp_enterprise = IcpProfile(
        id=_demo_uuid("icp:cloud-enterprise"),
        organization_id=demo_org.id,
        name="Cloud Infrastructure Expansion ICP (Fictional Demo)",
        description="Secondary ICP targeting scaling infrastructure & security buyers.",
        is_active=False,
    )
    db.add_all([icp_primary, icp_enterprise])
    db.flush()

    rule_specs = [
        (
            "Target Industry Match",
            "industry_match",
            {
                "industries": [
                    "Cybersecurity SaaS",
                    "FinTech",
                    "Cloud Infrastructure",
                    "Business Intelligence",
                ]
            },
            20,
        ),
        ("Employee Range 50-500", "employee_range", {"min": 50, "max": 500}, 15),
        (
            "Target Geography (NA / EU)",
            "geography",
            {"countries": ["United States", "United Kingdom", "Canada", "Germany"]},
            10,
        ),
        (
            "CRM / Cloud Tech Stack",
            "technology_match",
            {"technologies": ["HubSpot", "Snowflake", "Kubernetes"]},
            15,
        ),
        (
            "Active RevOps Hiring Signal",
            "hiring_signal",
            {"keywords": ["RevOps", "Sales Operations"]},
            10,
        ),
        ("Expansion / Funding Signal", "expansion_signal", {"types": ["expansion", "funding"]}, 15),
        (
            "Decision-Maker Contact Present",
            "decision_maker",
            {"seniorities": ["VP", "C-Level", "Director"]},
            10,
        ),
    ]
    for profile in (icp_primary, icp_enterprise):
        for idx, (rname, rtype, rcfg, rweight) in enumerate(rule_specs):
            db.add(
                ScoringRule(
                    id=_demo_uuid(f"rule:{profile.id}:{idx}"),
                    organization_id=demo_org.id,
                    icp_profile_id=profile.id,
                    name=rname,
                    rule_type=rtype,
                    config_json=rcfg,
                    weight=rweight,
                    is_enabled=True,
                )
            )

    # 2. Five Primary Fictional Businesses + 15 Regional/Product Divisions (20 Accounts total)
    created_accounts: list[Account] = []
    for b_idx, biz in enumerate(FIVE_FICTIONAL_BUSINESSES):
        variants = [
            (
                "",
                biz["name"],
                biz["domain"],
                biz["employee_count"],
                biz["icp_score"],
                biz["icp_tier"],
                biz["approval_status"],
                biz["sync_status"],
            ),
            (
                "-emea",
                f"{biz['name']} EMEA (Fictional)",
                f"emea.{biz['domain']}",
                max(40, biz["employee_count"] // 2),
                max(55, biz["icp_score"] - 8),
                "B",
                "pending_review",
                "not_synced",
            ),
            (
                "-apac",
                f"{biz['name']} APAC (Fictional)",
                f"apac.{biz['domain']}",
                max(30, biz["employee_count"] // 3),
                max(50, biz["icp_score"] - 14),
                "B",
                "pending_review",
                "not_synced",
            ),
            (
                "-labs",
                f"{biz['name']} Labs (Fictional)",
                f"labs.{biz['domain']}",
                max(25, biz["employee_count"] // 4),
                max(45, biz["icp_score"] - 19),
                "C",
                "rejected",
                "not_synced",
            ),
        ]
        for v_idx, (
            suffix,
            acc_name,
            acc_domain,
            emp_cnt,
            score_val,
            tier_val,
            app_status,
            sync_st,
        ) in enumerate(variants):
            acc_id = _demo_uuid(f"acc:{biz['key']}{suffix}")
            acc = Account(
                id=acc_id,
                organization_id=demo_org.id,
                name=acc_name,
                normalized_name=acc_name.lower(),
                domain=acc_domain,
                normalized_domain=acc_domain,
                website_url=f"https://{acc_domain}",
                industry=biz["industry"],
                employee_count=emp_cnt,
                employee_range=biz["employee_range"],
                hq_country=biz["country"],
                hq_city=biz["city"],
                description=biz["description"],
                icp_score=score_val,
                icp_tier=tier_val,
                qualification_status="qualified" if score_val >= 60 else "needs_review",
                approval_status=app_status,
                sync_status=sync_st,
                last_enriched_at=now - timedelta(hours=b_idx * 3 + v_idx),
                last_synced_at=(now - timedelta(hours=2)) if sync_st == "synced" else None,
                metadata_json={"is_fictional_demo": True, "parent_business": biz["name"]},
            )
            db.add(acc)
            created_accounts.append(acc)

            # LeadScore per account
            db.add(
                LeadScore(
                    id=_demo_uuid(f"score:{acc_id}"),
                    organization_id=demo_org.id,
                    account_id=acc_id,
                    icp_profile_id=icp_primary.id,
                    score=score_val,
                    tier=tier_val,
                    breakdown_json={
                        "is_fictional_demo": True,
                        "rules": [
                            {"rule": "Target Industry Match", "points": 20, "matched": True},
                            {"rule": "Employee Range 50-500", "points": 15, "matched": True},
                            {
                                "rule": "Decision-Maker Contact Present",
                                "points": 10,
                                "matched": True,
                            },
                        ],
                    },
                    calculated_at=now - timedelta(hours=b_idx + v_idx),
                )
            )

        # 5 Buying Signals per primary business (25 total)
        primary_acc_id = _demo_uuid(f"acc:{biz['key']}")
        for s_idx, (sig_type, sig_title, sig_conf) in enumerate(biz["signals"]):
            db.add(
                BuyingSignal(
                    id=_demo_uuid(f"sig:{biz['key']}:{s_idx}"),
                    organization_id=demo_org.id,
                    account_id=primary_acc_id,
                    signal_type=sig_type,
                    title=sig_title,
                    summary=(
                        f"[Fictional Demo Signal] Observed for {biz['name']} ({biz['industry']})."
                    ),
                    confidence=sig_conf,
                    evidence_snippet=f"Simulated demo evidence for {sig_title}.",
                    source_url=f"https://{biz['domain']}/news/signal-{s_idx + 1}",
                    detected_at=now - timedelta(days=s_idx + 1),
                    metadata_json={"is_fictional_demo": True},
                )
            )

        # 9 Contacts + 9 AccountContacts per primary business (45 contacts + 45 links = 90)
        for c_idx, (title, dept, seniority, person_name) in enumerate(CONTACT_ROLES):
            first_name, last_name = person_name.split(" ", 1)
            email = f"{first_name.lower()}.{last_name.lower()}.{biz['key']}@{biz['domain']}"
            cid = _demo_uuid(f"contact:{biz['key']}:{c_idx}")
            db.add(
                Contact(
                    id=cid,
                    organization_id=demo_org.id,
                    first_name=first_name,
                    last_name=last_name,
                    email=email,
                    normalized_email=email,
                    title=title,
                    department=dept,
                    seniority=seniority,
                    metadata_json={"is_fictional_demo": True},
                )
            )
            db.add(
                AccountContact(
                    id=_demo_uuid(f"acclink:{biz['key']}:{c_idx}"),
                    organization_id=demo_org.id,
                    account_id=primary_acc_id,
                    contact_id=cid,
                    is_primary=(c_idx == 0),
                )
            )

        # 2 AI Research Reports + 4 Sources + 2 Agent Runs per primary business (10 + 20 + 10 = 40)
        for r_idx in range(2):
            rid = _demo_uuid(f"research:{biz['key']}:{r_idx}")
            db.add(
                AiResearch(
                    id=rid,
                    organization_id=demo_org.id,
                    account_id=primary_acc_id,
                    model_name="simulated-demo-cache (no live xAI call)",
                    prompt_version="demo-v1",
                    overview=(
                        f"[Fictional Demo Research #{r_idx + 1}] {biz['name']} operates in "
                        f"{biz['industry']} with ~{biz['employee_count']} employees."
                    ),
                    business_model="B2B SaaS annual subscription with enterprise expansion tiers.",
                    pain_points_json=[
                        "Manual CSV enrichment and duplicate CRM records",
                        "Slow lead qualification handoffs between marketing and AE teams",
                    ],
                    icp_fit_explanation=(
                        f"Strong alignment ({biz['icp_score']}/100) based on {biz['industry']} "
                        f"focus and {biz['employee_count']} headcount."
                    ),
                    outreach_angle=(
                        "Highlight human-gated AI research and deterministic ICP scoring."
                    ),
                    raw_structured_json={"is_fictional_demo": True, "simulated": True},
                    status="completed",
                )
            )
            for src_idx in range(2):
                db.add(
                    AiResearchSource(
                        id=_demo_uuid(f"src:{biz['key']}:{r_idx}:{src_idx}"),
                        organization_id=demo_org.id,
                        ai_research_id=rid,
                        title=f"{biz['name']} Fictional Press Release {src_idx + 1}",
                        url=f"https://{biz['domain']}/demo-source-{r_idx}-{src_idx}",
                        snippet="Simulated public demo source citation.",
                        source_type="simulated_demo",
                    )
                )
            db.add(
                AiAgentRun(
                    id=_demo_uuid(f"airun:{biz['key']}:{r_idx}"),
                    organization_id=demo_org.id,
                    account_id=primary_acc_id,
                    agent_type="company_research",
                    status="completed",
                    output_json={
                        "latency_ms": 380 + b_idx * 40,
                        "total_tokens": 1100 + r_idx * 150,
                        "simulated_demo": True,
                    },
                    started_at=now - timedelta(hours=b_idx + 2),
                    finished_at=now - timedelta(hours=b_idx + 1),
                )
            )

        # 2 Approval Requests per primary business (10 total) + Actions (6 total)
        for a_idx in range(2):
            apid = _demo_uuid(f"approval:{biz['key']}:{a_idx}")
            ap_status = biz["approval_status"] if a_idx == 0 else "pending_review"
            db.add(
                ApprovalRequest(
                    id=apid,
                    organization_id=demo_org.id,
                    account_id=primary_acc_id,
                    ai_research_id=_demo_uuid(f"research:{biz['key']}:0"),
                    approval_type="crm_sync" if a_idx == 0 else "ai_research_review",
                    status=ap_status,
                    summary=(
                        f"[Fictional Demo] Review {biz['name']} research and "
                        "HubSpot sync readiness."
                    ),
                    proposed_changes_json={
                        "account_name": biz["name"],
                        "domain": biz["domain"],
                        "icp_score": biz["icp_score"],
                        "is_fictional_demo": True,
                    },
                )
            )
            if ap_status != "pending_review":
                db.add(
                    ApprovalAction(
                        id=_demo_uuid(f"apaction:{biz['key']}:{a_idx}"),
                        organization_id=demo_org.id,
                        approval_request_id=apid,
                        actor_user_id=demo_reviewer.id,
                        action=ap_status,
                        notes="[Fictional Demo] Reviewed in public sandbox.",
                        snapshot_json={"icp_score": biz["icp_score"]},
                    )
                )

    # 3. Simulated CRM Connection, Field Mappings, & Sync Logs (1 + 6 + 10 = 17)
    demo_crm = CrmConnection(
        id=_demo_uuid("crm:hubspot-simulated"),
        organization_id=demo_org.id,
        provider="hubspot",
        portal_id="DEMO-SIMULATED",
        encrypted_credentials="SIMULATED_DEMO_NO_LIVE_TOKEN",
        is_active=False,
        metadata_json={"simulated_demo": True, "note": "Never connects to real HubSpot"},
    )
    db.add(demo_crm)
    db.flush()

    for m_idx, (src, tgt) in enumerate(
        [
            ("name", "name"),
            ("normalized_domain", "domain"),
            ("industry", "industry"),
            ("employee_range", "numberofemployees"),
            ("hq_country", "country"),
            ("icp_score", "gtmflow_icp_score"),
        ]
    ):
        db.add(
            CrmFieldMapping(
                id=_demo_uuid(f"crmmap:{m_idx}"),
                organization_id=demo_org.id,
                crm_connection_id=demo_crm.id,
                source_field=src,
                target_property=tgt,
                direction="outbound",
                is_required=(m_idx < 2),
            )
        )

    for b_idx, biz in enumerate(FIVE_FICTIONAL_BUSINESSES):
        for s_idx in range(2):
            db.add(
                CrmSyncLog(
                    id=_demo_uuid(f"synclog:{biz['key']}:{s_idx}"),
                    organization_id=demo_org.id,
                    account_id=_demo_uuid(f"acc:{biz['key']}"),
                    crm_connection_id=demo_crm.id,
                    action="create_company" if s_idx == 0 else "update_company",
                    status="failed" if biz["sync_status"] == "failed" else "success",
                    request_payload_json={"simulated_demo": True, "domain": biz["domain"]},
                    response_payload_json={
                        "simulated_demo": True,
                        "hubspot_id": f"sim-hs-{b_idx + 1}0{s_idx}",
                    },
                    error_message="[Simulated Demo] Missing custom HubSpot property"
                    if biz["sync_status"] == "failed"
                    else None,
                    attempt_number=1,
                )
            )

    # 4. Automation Workflows, Steps & Executions (4 + 10 + 8 = 22)
    wf_specs = [
        (
            "High-Intent Cybersecurity & FinTech Research",
            "high_icp_score_reached",
            ["normalize_record", "enrich_account", "start_ai_research"],
        ),
        (
            "New Account Normalization & Dedup",
            "new_account_imported",
            ["normalize_record", "deduplicate_record", "calculate_icp_score"],
        ),
        (
            "Human-Gated HubSpot Sync Pipeline",
            "approval_granted",
            ["request_crm_sync", "send_notification"],
        ),
        (
            "Daily Scheduled ICP Refresh",
            "scheduled_execution",
            ["calculate_icp_score", "send_notification"],
        ),
    ]
    for w_idx, (w_name, w_trig, w_steps) in enumerate(wf_specs):
        wf_id = _demo_uuid(f"wf:{w_idx}")
        db.add(
            AutomationWorkflow(
                id=wf_id,
                organization_id=demo_org.id,
                name=w_name,
                trigger_type=w_trig,
                trigger_config_json={"is_fictional_demo": True, "conditions": []},
                is_active=(w_idx < 3),
            )
        )
        for st_idx, st_type in enumerate(w_steps):
            db.add(
                AutomationStep(
                    id=_demo_uuid(f"wfstep:{w_idx}:{st_idx}"),
                    organization_id=demo_org.id,
                    workflow_id=wf_id,
                    step_order=st_idx + 1,
                    step_type=st_type,
                    config_json={"simulated_demo": True},
                )
            )
        for ex_idx in range(2):
            db.add(
                AutomationExecution(
                    id=_demo_uuid(f"wfexec:{w_idx}:{ex_idx}"),
                    organization_id=demo_org.id,
                    workflow_id=wf_id,
                    account_id=_demo_uuid(
                        f"acc:{FIVE_FICTIONAL_BUSINESSES[(w_idx + ex_idx) % 5]['key']}"
                    ),
                    status="failed" if (w_idx == 2 and ex_idx == 1) else "completed",
                    context_json={"simulated_demo": True},
                    error_message="[Simulated Demo] Awaiting human approval"
                    if (w_idx == 2 and ex_idx == 1)
                    else None,
                    started_at=now - timedelta(hours=w_idx + ex_idx + 1),
                    finished_at=now - timedelta(hours=w_idx + ex_idx),
                )
            )

    # 5. Activity Events (25) & Background Jobs (15)
    event_types = [
        ("prospect_imported", "Fictional demo account imported", "success"),
        ("icp_scored", "Deterministic ICP score calculated", "success"),
        ("research_completed", "Simulated AI research generated", "success"),
        ("approval_requested", "Human approval requested", "info"),
        ("crm_sync_completed", "Simulated HubSpot sync logged", "success"),
    ]
    for b_idx, biz in enumerate(FIVE_FICTIONAL_BUSINESSES):
        acc_id = _demo_uuid(f"acc:{biz['key']}")
        for e_idx, (etype, etitle, estatus) in enumerate(event_types):
            db.add(
                ActivityEvent(
                    id=_demo_uuid(f"act:{biz['key']}:{e_idx}"),
                    organization_id=demo_org.id,
                    event_type=etype,
                    title=etitle,
                    description=f"[Fictional Demo] {etitle} for {biz['name']}.",
                    account_id=acc_id,
                    actor_type="system",
                    status=estatus,
                    metadata_json={"is_fictional_demo": True, "account_name": biz["name"]},
                )
            )

        for j_idx, (jtype, jstatus, jprog) in enumerate(
            [
                ("enrichment", "completed", 100),
                ("ai_research", "completed", 100),
                (
                    "hubspot_sync",
                    "failed" if biz["sync_status"] == "failed" else "completed",
                    60 if biz["sync_status"] == "failed" else 100,
                ),
            ]
        ):
            db.add(
                BackgroundJob(
                    id=_demo_uuid(f"job:{biz['key']}:{j_idx}"),
                    organization_id=demo_org.id,
                    celery_task_id=f"demo-task-{biz['key']}-{j_idx}",
                    job_type=jtype,
                    target_type="account",
                    target_id=acc_id,
                    status=jstatus,
                    progress=jprog,
                    error_message="[Simulated Demo] HubSpot property validation failed"
                    if jstatus == "failed"
                    else None,
                    metadata_json={"is_fictional_demo": True, "target": biz["name"]},
                    started_at=now - timedelta(hours=b_idx + 1),
                    finished_at=now - timedelta(hours=b_idx),
                )
            )

    db.commit()
    return {
        "accounts": len(created_accounts),
        "contacts": len(FIVE_FICTIONAL_BUSINESSES) * len(CONTACT_ROLES),
        "buying_signals": len(FIVE_FICTIONAL_BUSINESSES) * 5,
        "research_reports": len(FIVE_FICTIONAL_BUSINESSES) * 2,
        "approval_requests": len(FIVE_FICTIONAL_BUSINESSES) * 2,
        "activity_events": len(FIVE_FICTIONAL_BUSINESSES) * 5,
        "background_jobs": len(FIVE_FICTIONAL_BUSINESSES) * 3,
    }
