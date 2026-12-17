"""Tests for event idempotency, cross-source deduplication, and conflict escalation."""

from app.models import Lead
from app.services.llm_service import LLMService
from app.workflow import run_lead_workflow


def test_duplicate_event_id_is_idempotent(db_session):
    payload = {
        "event_id": "dup_evt_01",
        "username": "rahul_ig",
        "message": "Need e-commerce website, budget Rs 60000, timeline 7 days.",
    }
    svc = LLMService(mode="offline")
    r1 = run_lead_workflow(db_session, "instagram", payload, llm_service=svc)
    r2 = run_lead_workflow(db_session, "instagram", payload, llm_service=svc)

    assert r1.is_duplicate_event is False
    assert r2.is_duplicate_event is True
    assert r1.lead_id == r2.lead_id
    assert db_session.query(Lead).count() == 1


def test_cross_source_deduplication_merges_without_overwriting(db_session):
    svc = LLMService(mode="offline")
    ig_payload = {
        "event_id": "cs_ig_01",
        "username": "ananya_ig",
        "message": "Need a website, budget Rs 50000 in 10 days. Email ananya@studio.in",
    }
    web_payload = {
        "event_id": "cs_web_01",
        "name": "Ananya Verma",
        "email": "ananya@studio.in",
        "phone": "9811122233",
        "requirement": "Business website and SEO",
        "budget": None,
        "timeline": None,
    }
    r1 = run_lead_workflow(db_session, "instagram", ig_payload, llm_service=svc)
    r2 = run_lead_workflow(db_session, "website", web_payload, llm_service=svc)

    assert r2.is_cross_source_duplicate is True
    assert r2.lead_id == r1.lead_id
    assert db_session.query(Lead).count() == 1

    lead = db_session.query(Lead).filter(Lead.lead_id == r1.lead_id).first()
    assert lead.customer_name == "Ananya Verma"
    assert lead.budget == 50000  # Not overwritten by None!
    assert lead.instagram_username == "ananya_ig"


def test_conflicting_identity_routes_to_human_review(db_session):
    svc = LLMService(mode="offline")
    p1 = {
        "event_id": "conf_01",
        "name": "Priya",
        "email": "priya1@example.com",
        "phone": "9876543210",
        "requirement": "Need SaaS website",
        "budget": 60000,
        "timeline": "7 days",
    }
    p2 = {
        "event_id": "conf_02",
        "name": "Priya",
        "email": "different@other.com",
        "phone": "9876543210",
        "requirement": "Need SaaS website",
        "budget": 60000,
        "timeline": "7 days",
    }
    run_lead_workflow(db_session, "website", p1, llm_service=svc)
    r2 = run_lead_workflow(db_session, "website", p2, llm_service=svc)

    assert r2.review_id is not None
    assert "Conflicting identity fields" in (r2.escalation_reason or "")
    assert r2.actions_created[0].action_type == "blocked_for_human_review"
