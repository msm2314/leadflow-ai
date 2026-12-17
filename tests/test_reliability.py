"""Tests for reliability: malformed LLM JSON, timeouts, rate limits, retry exhaustion, and log masking."""

from app.services.llm_service import LLMService, LLMTransientError
from app.utils.logging_utils import mask_sensitive_text
from app.workflow import run_lead_workflow


def test_malformed_llm_response_retries_and_degrades_safely(db_session):
    calls = {"count": 0}

    def bad_json_fn(_prompt: str, _model: str) -> str:
        calls["count"] += 1
        return "not valid json {{{"

    svc = LLMService(mode="live", max_retries=3, call_fn=bad_json_fn)
    res = run_lead_workflow(
        db_session,
        "instagram",
        {"event_id": "rel_bad_json", "username": "u1", "message": "Need a website Rs 50000 in 7 days"},
        llm_service=svc,
    )
    assert calls["count"] == 3
    assert res.llm_mode_used == "degraded_api_error"
    assert res.review_id is not None  # Degraded mode escalates to human review


def test_rate_limit_and_timeout_retry_exhaustion(db_session):
    calls = {"count": 0}

    def rate_limit_fn(_prompt: str, _model: str) -> str:
        calls["count"] += 1
        raise LLMTransientError("429 Rate limit exceeded")

    svc = LLMService(mode="live", max_retries=2, call_fn=rate_limit_fn)
    res = run_lead_workflow(
        db_session,
        "website",
        {"event_id": "rel_429", "requirement": "Need web app", "budget": 50000, "timeline": "7 days"},
        llm_service=svc,
    )
    assert calls["count"] == 2
    assert res.llm_mode_used == "degraded_api_error"
    assert res.review_id is not None


def test_sensitive_info_masking_in_logs():
    raw = "User rahul@example.com phone 9876543210 key AIzaSyD1234567890abcdef"
    masked = mask_sensitive_text(raw)
    assert "rahul@example.com" not in masked
    assert "9876543210" not in masked
    assert "AIzaSyD1234567890abcdef" not in masked
    assert "***REDACTED***" in masked
