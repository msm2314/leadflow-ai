"""Agent 2: Qualification Agent using Gemini structured output & strict validation."""

import uuid
from typing import Optional

from app.schemas import NormalizedCaptureData, QualifiedLeadRecord
from app.services.llm_service import LLMService
from app.utils.normalizers import (
    normalize_currency,
    normalize_email,
    normalize_phone,
    normalize_username,
)


def qualify_captured_lead(
    captured: NormalizedCaptureData,
    llm_service: Optional[LLMService] = None,
    prompt_version: Optional[str] = None,
) -> tuple[QualifiedLeadRecord, int, Optional[str]]:
    """Run LLM extraction + deterministic field validation & normalization.

    Returns:
        (QualifiedLeadRecord, retry_count, error_message)
    """
    service = llm_service or LLMService()
    llm_out, llm_mode_used, retry_count, error_message = service.qualify_lead(
        captured, prompt_version=prompt_version
    )

    invalid_fields: list[str] = []

    # Validate & normalize email (prefer explicit if valid, else LLM extracted)
    raw_email = captured.raw_payload.get("email") or llm_out.email
    norm_email = normalize_email(raw_email) if raw_email else None
    if raw_email and not norm_email:
        invalid_fields.append("email")

    # Validate & normalize phone
    raw_phone = captured.raw_payload.get("phone") or llm_out.phone
    norm_phone = normalize_phone(raw_phone) if raw_phone else None
    if raw_phone and not norm_phone:
        invalid_fields.append("phone")

    norm_username = normalize_username(captured.instagram_username or llm_out.instagram_username)
    norm_currency = normalize_currency(llm_out.currency or captured.explicit_currency)

    budget = llm_out.budget if llm_out.budget is not None else captured.explicit_budget
    if budget is not None and (budget < 0 or budget > 1_000_000_000):
        invalid_fields.append("budget")
        budget = None

    timeline_days = llm_out.timeline_days
    if timeline_days is not None and (timeline_days < 1 or timeline_days > 3650):
        invalid_fields.append("timeline_days")
        timeline_days = None

    # Compute deterministic missing_information list so it's always accurate
    missing = list(llm_out.missing_information or [])
    if not (captured.customer_name or llm_out.customer_name) and "name" not in missing:
        missing.append("name")
    if not norm_email and "email" not in missing:
        missing.append("email")
    if not norm_phone and "phone" not in missing:
        missing.append("phone")
    if budget is None and "budget" not in missing:
        missing.append("budget")
    if timeline_days is None and "timeline_days" not in missing:
        missing.append("timeline_days")

    record = QualifiedLeadRecord(
        lead_id=f"lead_{uuid.uuid4().hex[:12]}",
        source=captured.source,
        source_event_id=captured.source_event_id,
        customer_name=captured.customer_name or llm_out.customer_name,
        instagram_username=norm_username,
        email=norm_email,
        phone=norm_phone,
        company_name=captured.company_name or llm_out.company_name,
        requirement=llm_out.requirement or captured.raw_message[:300],
        budget=budget,
        currency=norm_currency,
        timeline_days=timeline_days,
        purchase_intent=llm_out.purchase_intent,
        requirement_fit=llm_out.requirement_fit,
        missing_information=sorted(set(missing)),
        clarifying_questions=llm_out.clarifying_questions[:2],
        qualification_summary=llm_out.qualification_summary,
        supporting_evidence=llm_out.supporting_evidence,
        extraction_confidence=llm_out.extraction_confidence,
        suspicious_input_indicators=llm_out.suspicious_input_indicators,
        invalid_fields=invalid_fields,
        llm_mode_used=llm_mode_used,
        timestamp=captured.timestamp,
    )
    return record, retry_count, error_message
