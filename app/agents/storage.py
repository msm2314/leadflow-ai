"""Agent 3: Deduplication and SQLite Persistence Agent."""

from dataclasses import dataclass, field
from typing import Any
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import Lead, LeadEvent
from app.schemas import NormalizedCaptureData, QualifiedLeadRecord
from app.services.deduplication import check_deduplication, merge_lead_fields
from app.services.status_machine import LeadStatus


@dataclass
class StorageOutcome:
    """Result of persisting or merging a lead and its inbound event."""

    lead: Lead
    is_duplicate_event: bool = False
    is_cross_source_duplicate: bool = False
    conflicting_fields: dict[str, dict[str, Any]] = field(default_factory=dict)


def store_qualified_lead(
    db: Session,
    captured: NormalizedCaptureData,
    qualified: QualifiedLeadRecord,
) -> StorageOutcome:
    """Persist or deduplicate a qualified lead inside a database transaction."""
    dedup = check_deduplication(db, qualified)

    if dedup.is_duplicate_event and dedup.existing_lead is not None:
        return StorageOutcome(
            lead=dedup.existing_lead,
            is_duplicate_event=True,
            is_cross_source_duplicate=dedup.is_cross_source_duplicate,
        )

    try:
        has_conflict = bool(dedup.conflicting_fields)
        if dedup.existing_lead is not None:
            lead = dedup.existing_lead
            merge_lead_fields(lead, qualified, has_conflict=has_conflict)
        else:
            lead = Lead(
                lead_id=qualified.lead_id,
                primary_source=qualified.source,
                customer_name=qualified.customer_name,
                instagram_username=qualified.instagram_username,
                email=qualified.email,
                phone=qualified.phone,
                company_name=qualified.company_name,
                requirement=qualified.requirement,
                budget=qualified.budget,
                currency=qualified.currency,
                timeline_days=qualified.timeline_days,
                purchase_intent=qualified.purchase_intent,
                requirement_fit=qualified.requirement_fit,
                missing_information=qualified.missing_information,
                clarifying_questions=qualified.clarifying_questions,
                qualification_summary=qualified.qualification_summary,
                supporting_evidence=qualified.supporting_evidence,
                extraction_confidence=qualified.extraction_confidence,
                suspicious_input_indicators=qualified.suspicious_input_indicators,
                status=LeadStatus.QUALIFYING.value,
                owner="ai_agent",
            )
            db.add(lead)
            db.flush()

        event = LeadEvent(
            lead_id=lead.lead_id,
            source=captured.source,
            source_event_id=captured.source_event_id,
            raw_payload=captured.raw_payload,
            normalized_message=captured.raw_message,
            is_duplicate_event=False,
            is_cross_source_duplicate=dedup.is_cross_source_duplicate,
        )
        db.add(event)
        db.commit()
        db.refresh(lead)

        return StorageOutcome(
            lead=lead,
            is_duplicate_event=False,
            is_cross_source_duplicate=dedup.is_cross_source_duplicate,
            conflicting_fields=dedup.conflicting_fields,
        )
    except SQLAlchemyError:
        db.rollback()
        raise
