"""Human-in-the-loop review queue management."""

import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from sqlalchemy.orm import Session

from app.models import ActionLog, HumanReviewItem, Lead
from app.services.status_machine import LeadStatus, transition_lead_status


def create_review_item(
    db: Session,
    lead_id: str,
    source_event_id: str,
    reason: str,
    risk_level: str = "medium",
    suspicious_indicators: Optional[list[str]] = None,
    conflicting_fields: Optional[dict[str, Any]] = None,
    raw_excerpt: Optional[str] = None,
) -> HumanReviewItem:
    """Create a pending human review item and flag the associated lead."""
    existing = (
        db.query(HumanReviewItem)
        .filter(
            HumanReviewItem.lead_id == lead_id,
            HumanReviewItem.source_event_id == source_event_id,
            HumanReviewItem.status == "pending",
        )
        .first()
    )
    if existing:
        return existing

    item = HumanReviewItem(
        review_id=f"rev_{uuid.uuid4().hex[:12]}",
        lead_id=lead_id,
        source_event_id=source_event_id,
        reason=reason,
        risk_level=risk_level,
        suspicious_indicators=suspicious_indicators or [],
        conflicting_fields=conflicting_fields or {},
        raw_excerpt=(raw_excerpt or "")[:500],
        status="pending",
    )
    db.add(item)

    lead = db.query(Lead).filter(Lead.lead_id == lead_id).first()
    if lead:
        lead.status = transition_lead_status(lead.status, LeadStatus.HANDED_OVER)
        lead.owner = "human_reviewer"
        lead.is_flagged = True

    db.flush()
    return item


def decide_review_item(
    db: Session,
    review_id: str,
    decision: str,
    reviewer: str,
    notes: Optional[str] = None,
) -> Optional[HumanReviewItem]:
    """Approve or reject a pending human review item and log the audit action."""
    if decision not in {"approved", "rejected"}:
        raise ValueError("Decision must be 'approved' or 'rejected'")

    item = db.query(HumanReviewItem).filter(HumanReviewItem.review_id == review_id).first()
    if not item:
        return None
    if item.status != "pending":
        raise ValueError(f"Review {review_id} is already {item.status}")

    item.status = decision
    item.reviewer = reviewer
    item.decision_notes = notes
    item.decided_at = datetime.now(timezone.utc)

    lead = db.query(Lead).filter(Lead.lead_id == item.lead_id).first()
    if lead:
        target_status = LeadStatus.SCORED if decision == "approved" else LeadStatus.CLOSED
        lead.status = transition_lead_status(lead.status, target_status)
        lead.owner = reviewer
        if decision == "approved":
            lead.is_flagged = False

    audit_key = f"review:{review_id}:{decision}"
    existing_log = db.query(ActionLog).filter(ActionLog.idempotency_key == audit_key).first()
    if not existing_log:
        db.add(
            ActionLog(
                lead_id=item.lead_id,
                source_event_id=item.source_event_id,
                idempotency_key=audit_key,
                action_type=f"human_review_{decision}",
                classification=lead.classification if lead else None,
                priority="high",
                is_simulated=True,
                status="completed",
                summary=f"Human reviewer '{reviewer}' marked review {review_id} as {decision}.",
                draft_message=notes,
                action_payload={"review_id": review_id, "reviewer": reviewer, "decision": decision},
            )
        )

    db.commit()
    db.refresh(item)
    return item
