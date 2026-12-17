"""Lead deduplication, cross-source matching, and identity conflict detection."""

from dataclasses import dataclass, field
from typing import Any, Optional
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import Lead, LeadEvent
from app.schemas import QualifiedLeadRecord


@dataclass
class DeduplicationOutcome:
    """Result of checking for duplicate events and cross-source leads."""

    is_duplicate_event: bool = False
    is_cross_source_duplicate: bool = False
    existing_lead: Optional[Lead] = None
    conflicting_fields: dict[str, dict[str, Any]] = field(default_factory=dict)


def find_existing_event(db: Session, source: str, source_event_id: str) -> Optional[LeadEvent]:
    """Check if this exact (source, source_event_id) has already been processed."""
    return (
        db.query(LeadEvent)
        .filter(
            LeadEvent.source == source,
            LeadEvent.source_event_id == source_event_id,
        )
        .first()
    )


def check_deduplication(db: Session, qualified: QualifiedLeadRecord) -> DeduplicationOutcome:
    """Check webhook idempotency and cross-source lead identity matches."""
    existing_event = find_existing_event(db, qualified.source, qualified.source_event_id)
    if existing_event is not None:
        existing_lead = None
        if existing_event.lead_id:
            existing_lead = db.query(Lead).filter(Lead.lead_id == existing_event.lead_id).first()
        return DeduplicationOutcome(
            is_duplicate_event=True,
            is_cross_source_duplicate=existing_event.is_cross_source_duplicate,
            existing_lead=existing_lead,
        )

    filters = []
    if qualified.email:
        filters.append(Lead.email == qualified.email)
    if qualified.phone:
        filters.append(Lead.phone == qualified.phone)
    if qualified.instagram_username:
        filters.append(Lead.instagram_username == qualified.instagram_username)

    if not filters:
        return DeduplicationOutcome()

    candidates = db.query(Lead).filter(or_(*filters)).all()
    if not candidates:
        return DeduplicationOutcome()

    # Prefer match on email or phone first, then instagram_username
    matched = candidates[0]
    for cand in candidates:
        if qualified.email and cand.email == qualified.email:
            matched = cand
            break
        if qualified.phone and cand.phone == qualified.phone:
            matched = cand
            break

    conflicts: dict[str, dict[str, Any]] = {}
    if qualified.email and matched.email and qualified.email != matched.email:
        conflicts["email"] = {"existing": matched.email, "incoming": qualified.email}
    if qualified.phone and matched.phone and qualified.phone != matched.phone:
        conflicts["phone"] = {"existing": matched.phone, "incoming": qualified.phone}
    if (
        qualified.instagram_username
        and matched.instagram_username
        and qualified.instagram_username != matched.instagram_username
    ):
        conflicts["instagram_username"] = {
            "existing": matched.instagram_username,
            "incoming": qualified.instagram_username,
        }

    is_cross_source = matched.primary_source != qualified.source
    return DeduplicationOutcome(
        is_duplicate_event=False,
        is_cross_source_duplicate=is_cross_source,
        existing_lead=matched,
        conflicting_fields=conflicts,
    )


def merge_lead_fields(existing: Lead, incoming: QualifiedLeadRecord, has_conflict: bool) -> None:
    """Safely enrich existing Lead without overwriting verified info with missing/lower-quality data."""
    if not existing.customer_name and incoming.customer_name:
        existing.customer_name = incoming.customer_name
    if not existing.company_name and incoming.company_name:
        existing.company_name = incoming.company_name

    if not has_conflict:
        if not existing.email and incoming.email:
            existing.email = incoming.email
        if not existing.phone and incoming.phone:
            existing.phone = incoming.phone
        if not existing.instagram_username and incoming.instagram_username:
            existing.instagram_username = incoming.instagram_username

    if incoming.requirement and (
        not existing.requirement or len(incoming.requirement) > len(existing.requirement)
    ):
        existing.requirement = incoming.requirement

    if existing.budget is None and incoming.budget is not None:
        existing.budget = incoming.budget
        existing.currency = incoming.currency or existing.currency
    if existing.timeline_days is None and incoming.timeline_days is not None:
        existing.timeline_days = incoming.timeline_days

    if incoming.qualification_summary:
        existing.qualification_summary = incoming.qualification_summary
    if incoming.supporting_evidence:
        merged_evidence = dict(existing.supporting_evidence or {})
        merged_evidence.update(incoming.supporting_evidence)
        existing.supporting_evidence = merged_evidence

    if incoming.extraction_confidence is not None:
        prev_conf = existing.extraction_confidence or 0.0
        if incoming.extraction_confidence >= prev_conf:
            existing.extraction_confidence = incoming.extraction_confidence
            existing.purchase_intent = incoming.purchase_intent
            existing.requirement_fit = incoming.requirement_fit
            existing.missing_information = incoming.missing_information

    if incoming.suspicious_input_indicators:
        merged_ind = list(dict.fromkeys((existing.suspicious_input_indicators or []) + incoming.suspicious_input_indicators))
        existing.suspicious_input_indicators = merged_ind

    existing.duplicate_count = (existing.duplicate_count or 0) + 1
