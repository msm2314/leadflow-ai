"""Agent 5: Safe, idempotent Action Router and Simulated Action Executor."""

from typing import Any, Optional
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import ActionLog, Lead
from app.schemas import GuardrailResult, ScoringResult
from app.services.llm_service import LLMService
from app.services.review_service import create_review_item
from app.services.status_machine import LeadStatus, transition_lead_status


def _create_action_idempotent(
    db: Session,
    lead_id: str,
    source_event_id: str,
    action_type: str,
    classification: Optional[str],
    priority: str,
    status: str,
    summary: str,
    draft_message: Optional[str] = None,
    action_payload: Optional[dict[str, Any]] = None,
) -> tuple[ActionLog, bool]:
    """Insert an ActionLog only if idempotency_key has not been executed yet."""
    idempotency_key = f"{lead_id}:{source_event_id}:{action_type}"
    existing = (
        db.query(ActionLog)
        .filter(ActionLog.idempotency_key == idempotency_key)
        .first()
    )
    if existing:
        return existing, False

    log = ActionLog(
        lead_id=lead_id,
        source_event_id=source_event_id,
        idempotency_key=idempotency_key,
        action_type=action_type,
        classification=classification,
        priority=priority,
        is_simulated=True,
        status=status,
        summary=summary,
        draft_message=draft_message,
        action_payload=action_payload or {},
    )
    db.add(log)
    db.flush()
    return log, True


def execute_lead_actions(
    db: Session,
    lead: Lead,
    source_event_id: str,
    scoring: ScoringResult,
    guardrail: GuardrailResult,
    conflicting_fields: Optional[dict[str, Any]] = None,
    raw_message: str = "",
    llm_service: Optional[LLMService] = None,
) -> tuple[list[ActionLog], Optional[str], Optional[str]]:
    """Route actions based on guardrails, identity conflicts, and lead classification.

    Returns:
        (created_actions, review_id, escalation_reason)
    """
    settings = get_settings()

    # 1. Opt-out enforcement: never message an opted-out lead
    if lead.status == LeadStatus.OPTED_OUT.value or guardrail.is_opt_out:
        lead.status = transition_lead_status(lead.status, LeadStatus.OPTED_OUT)
        opt_log, _ = _create_action_idempotent(
            db=db,
            lead_id=lead.lead_id,
            source_event_id=source_event_id,
            action_type="opt_out_recorded",
            classification=scoring.classification,
            priority="high",
            status="blocked_opted_out",
            summary="Lead opted out. All automated follow-ups permanently blocked.",
        )
        db.commit()
        db.refresh(opt_log)
        return [opt_log], None, "Lead opted out"

    # 2. Per-lead automated message rate limit
    sent_count = (
        db.query(ActionLog)
        .filter(
            ActionLog.lead_id == lead.lead_id,
            ActionLog.action_type.in_(
                [
                    "personalized_response_draft",
                    "meeting_booking_invite_simulated",
                    "followup_message_draft",
                    "nurture_response_draft",
                ]
            ),
        )
        .count()
    )
    if sent_count >= settings.max_automated_messages_per_lead:
        review = create_review_item(
            db=db,
            lead_id=lead.lead_id,
            source_event_id=source_event_id,
            reason=f"Automated message rate limit reached ({sent_count}/{settings.max_automated_messages_per_lead})",
            risk_level="low",
            raw_excerpt=raw_message,
        )
        rate_log, _ = _create_action_idempotent(
            db=db,
            lead_id=lead.lead_id,
            source_event_id=source_event_id,
            action_type="blocked_rate_limit_handover",
            classification=scoring.classification,
            priority="medium",
            status="blocked_pending_review",
            summary=f"Automated outreach capped at {settings.max_automated_messages_per_lead} messages; handed over ({review.review_id}).",
            action_payload={"review_id": review.review_id, "sent_count": sent_count},
        )
        db.commit()
        db.refresh(rate_log)
        return [rate_log], review.review_id, "Automated message rate limit reached"

    has_conflict = bool(conflicting_fields)
    if guardrail.should_escalate or guardrail.is_suspicious or has_conflict:
        reasons = list(guardrail.reasons)
        if has_conflict:
            reasons.append(f"Conflicting identity fields detected: {', '.join(conflicting_fields.keys())}")
        reason_text = "; ".join(reasons) or "Escalated for human review"
        risk_level = "high" if (guardrail.is_suspicious or has_conflict) else guardrail.risk_level
        if risk_level == "none":
            risk_level = "medium"

        review = create_review_item(
            db=db,
            lead_id=lead.lead_id,
            source_event_id=source_event_id,
            reason=reason_text,
            risk_level=risk_level,
            suspicious_indicators=guardrail.matched_patterns,
            conflicting_fields=conflicting_fields or {},
            raw_excerpt=raw_message,
        )
        blocked_log, _ = _create_action_idempotent(
            db=db,
            lead_id=lead.lead_id,
            source_event_id=source_event_id,
            action_type="blocked_for_human_review",
            classification=scoring.classification,
            priority="high",
            status="blocked_pending_review",
            summary=f"Automatic external actions blocked. Routed to human review ({review.review_id}): {reason_text}",
            action_payload={"review_id": review.review_id, "risk_level": risk_level},
        )
        db.commit()
        db.refresh(blocked_log)
        return [blocked_log], review.review_id, reason_text

    service = llm_service or LLMService()
    draft = service.generate_followup_draft(
        customer_name=lead.customer_name,
        classification=scoring.classification,
        requirement=lead.requirement,
        missing_information=scoring.missing_information,
        recommended_next_action=scoring.recommended_next_action,
    )

    actions: list[ActionLog] = []

    if scoring.classification == "Hot":
        a1, _ = _create_action_idempotent(
            db=db,
            lead_id=lead.lead_id,
            source_event_id=source_event_id,
            action_type="high_priority_sales_task",
            classification="Hot",
            priority="high",
            status="executed_simulated",
            summary=f"[SIMULATED] High-priority sales task created for {lead.customer_name or lead.lead_id} (Score: {scoring.total_score}/100).",
            action_payload={"sla_minutes": 30, "channel": lead.primary_source},
        )
        a2, _ = _create_action_idempotent(
            db=db,
            lead_id=lead.lead_id,
            source_event_id=source_event_id,
            action_type="sales_notification",
            classification="Hot",
            priority="high",
            status="executed_simulated",
            summary=f"[SIMULATED] Sales alert dispatched for Hot lead {lead.lead_id}.",
            action_payload={"target": "sales_team_channel", "score": scoring.total_score},
        )
        a3, _ = _create_action_idempotent(
            db=db,
            lead_id=lead.lead_id,
            source_event_id=source_event_id,
            action_type="personalized_response_draft",
            classification="Hot",
            priority="high",
            status="draft_ready_simulated",
            summary="[SIMULATED] Personalized Hot-lead response draft generated (requires human send).",
            draft_message=draft,
        )
        a4, _ = _create_action_idempotent(
            db=db,
            lead_id=lead.lead_id,
            source_event_id=source_event_id,
            action_type="meeting_booking_invite_simulated",
            classification="Hot",
            priority="high",
            status="executed_simulated",
            summary="[SIMULATED] Consultation booking link (Teams / Google Meet) prepared for Hot lead.",
            draft_message="Would you like to book a 20-minute consultation on Google Meet or Microsoft Teams? Please share your preferred time window.",
            action_payload={"platforms": ["Google Meet", "Microsoft Teams"], "duration_minutes": 20},
        )
        actions.extend([a1, a2, a3, a4])

    elif scoring.classification == "Warm":
        a1, _ = _create_action_idempotent(
            db=db,
            lead_id=lead.lead_id,
            source_event_id=source_event_id,
            action_type="followup_task",
            classification="Warm",
            priority="medium",
            status="executed_simulated",
            summary=f"[SIMULATED] Follow-up task scheduled to collect missing info: {', '.join(scoring.missing_information) or 'scope confirmation'}.",
            action_payload={"missing_information": scoring.missing_information},
        )
        a2, _ = _create_action_idempotent(
            db=db,
            lead_id=lead.lead_id,
            source_event_id=source_event_id,
            action_type="followup_message_draft",
            classification="Warm",
            priority="medium",
            status="draft_ready_simulated",
            summary="[SIMULATED] Warm-lead follow-up draft generated requesting missing information.",
            draft_message=draft,
        )
        actions.extend([a1, a2])

    else:
        a1, _ = _create_action_idempotent(
            db=db,
            lead_id=lead.lead_id,
            source_event_id=source_event_id,
            action_type="nurture_queue_addition",
            classification="Cold",
            priority="low",
            status="executed_simulated",
            summary=f"[SIMULATED] Added Cold lead {lead.lead_id} to automated nurture queue.",
            action_payload={"cadence": "monthly_digest"},
        )
        a2, _ = _create_action_idempotent(
            db=db,
            lead_id=lead.lead_id,
            source_event_id=source_event_id,
            action_type="nurture_response_draft",
            classification="Cold",
            priority="low",
            status="draft_ready_simulated",
            summary="[SIMULATED] Low-priority nurture response draft generated.",
            draft_message=draft,
        )
        actions.extend([a1, a2])

    lead.status = transition_lead_status(lead.status, LeadStatus.FOLLOWUP_SENT)
    db.commit()
    for a in actions:
        db.refresh(a)
    return actions, None, None
