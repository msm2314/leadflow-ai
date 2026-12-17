"""Tests for schema validation, contact normalization, and missing information."""

from datetime import datetime, timezone
from app.agents.qualification import qualify_captured_lead
from app.schemas import NormalizedCaptureData
from app.services.llm_service import LLMService


def test_invalid_email_and_phone_are_rejected_and_flagged():
    captured = NormalizedCaptureData(
        source="website",
        source_event_id="val_01",
        customer_name="Bad Contact",
        raw_message="Need a business website, budget Rs 50000, 7 days",
        explicit_budget=50000,
        explicit_currency="INR",
        explicit_timeline="7 days",
        timestamp=datetime.now(timezone.utc),
        raw_payload={"email": "not-an-email", "phone": "123"},
    )
    qualified, _, _ = qualify_captured_lead(captured, llm_service=LLMService(mode="offline"))
    assert qualified.email is None
    assert qualified.phone is None
    assert "email" in qualified.invalid_fields
    assert "phone" in qualified.invalid_fields


def test_missing_information_tracked_accurately():
    captured = NormalizedCaptureData(
        source="instagram",
        source_event_id="val_02",
        instagram_username="anon_user",
        raw_message="Interested in a website redesign.",
        timestamp=datetime.now(timezone.utc),
        raw_payload={},
    )
    qualified, _, _ = qualify_captured_lead(captured, llm_service=LLMService(mode="offline"))
    assert "budget" in qualified.missing_information
    assert "timeline_days" in qualified.missing_information
    assert "email" in qualified.missing_information
