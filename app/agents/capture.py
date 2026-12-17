"""Agent 1: Capture Agent for multi-source webhook normalization."""

from datetime import datetime, timezone

from app.schemas import (
    InstagramLeadPayload,
    NormalizedCaptureData,
    WebsiteLeadPayload,
)
from app.utils.normalizers import (
    normalize_currency,
    normalize_email,
    normalize_phone,
    normalize_username,
)


def capture_instagram_lead(payload: InstagramLeadPayload) -> NormalizedCaptureData:
    """Normalize an Instagram-style webhook payload into internal format."""
    return NormalizedCaptureData(
        source="instagram",
        source_event_id=payload.event_id.strip(),
        customer_name=None,
        instagram_username=normalize_username(payload.username),
        email=None,
        phone=None,
        company_name=None,
        raw_message=payload.message.strip(),
        explicit_budget=None,
        explicit_currency=None,
        explicit_timeline=None,
        timestamp=payload.timestamp or datetime.now(timezone.utc),
        raw_payload=payload.model_dump(mode="json"),
    )


def capture_website_lead(payload: WebsiteLeadPayload) -> NormalizedCaptureData:
    """Normalize a Website-style contact form payload into internal format."""
    parts = [payload.requirement.strip()]
    if payload.budget is not None:
        curr = payload.currency or "INR"
        parts.append(f"Budget: {curr} {payload.budget:g}")
    if payload.timeline:
        parts.append(f"Timeline: {payload.timeline.strip()}")

    return NormalizedCaptureData(
        source="website",
        source_event_id=payload.event_id.strip(),
        customer_name=payload.name.strip() if payload.name else None,
        instagram_username=None,
        email=normalize_email(payload.email) if payload.email else None,
        phone=normalize_phone(payload.phone) if payload.phone else None,
        company_name=payload.company.strip() if payload.company else None,
        raw_message=" | ".join(parts),
        explicit_budget=payload.budget,
        explicit_currency=normalize_currency(payload.currency) if payload.currency else ("INR" if payload.budget is not None else None),
        explicit_timeline=payload.timeline.strip() if payload.timeline else None,
        timestamp=payload.timestamp or datetime.now(timezone.utc),
        raw_payload=payload.model_dump(mode="json"),
    )
