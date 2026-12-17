"""Agent 4: Deterministic, explainable lead scoring engine."""

from typing import Optional
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Lead, ScoringHistory
from app.schemas import ParameterScores, QualifiedLeadRecord, ScoringResult
from app.services.status_machine import LeadStatus, transition_lead_status


CURRENCY_TO_INR = {
    "INR": 1.0,
    "USD": 85.0,
    "EUR": 92.0,
    "GBP": 108.0,
}


def _score_purchase_intent(intent: str) -> tuple[int, str]:
    mapping = {
        "high": (30, "High purchase intent (30/30)"),
        "medium": (18, "Moderate purchase intent (18/30)"),
        "low": (6, "Low purchase intent (6/30)"),
        "unclear": (8, "Unclear purchase intent (8/30)"),
    }
    return mapping.get(intent, (8, "Unclear purchase intent (8/30)"))


def _score_budget(budget: Optional[float], currency: Optional[str]) -> tuple[int, str]:
    if budget is None:
        return 6, "Budget not specified (6/25)"
    rate = CURRENCY_TO_INR.get((currency or "INR").upper(), 1.0)
    inr_val = budget * rate
    if inr_val >= 50000:
        return 25, f"Strong budget >= INR 50,000 ({inr_val:,.0f} INR est., 25/25)"
    if inr_val >= 25000:
        return 18, f"Moderate budget INR 25,000-49,999 ({inr_val:,.0f} INR est., 18/25)"
    if inr_val >= 10000:
        return 10, f"Entry budget INR 10,000-24,999 ({inr_val:,.0f} INR est., 10/25)"
    return 4, f"Low budget < INR 10,000 ({inr_val:,.0f} INR est., 4/25)"


def _score_urgency(timeline_days: Optional[int]) -> tuple[int, str]:
    if timeline_days is None:
        return 6, "Timeline not specified (6/25)"
    if timeline_days <= 7:
        return 25, f"Urgent timeline <= 7 days ({timeline_days}d, 25/25)"
    if timeline_days <= 14:
        return 20, f"Near-term timeline 8-14 days ({timeline_days}d, 20/25)"
    if timeline_days <= 30:
        return 15, f"Standard timeline 15-30 days ({timeline_days}d, 15/25)"
    if timeline_days <= 60:
        return 8, f"Flexible timeline 31-60 days ({timeline_days}d, 8/25)"
    return 4, f"Long-term timeline > 60 days ({timeline_days}d, 4/25)"


def _score_requirement_fit(fit: str) -> tuple[int, str]:
    mapping = {
        "strong": (20, "Strong fit for digital services (20/20)"),
        "moderate": (13, "Moderate fit for digital services (13/20)"),
        "weak": (4, "Weak fit for digital services (4/20)"),
        "unknown": (6, "Unknown requirement fit (6/20)"),
    }
    return mapping.get(fit, (6, "Unknown requirement fit (6/20)"))


def compute_deterministic_score(
    qualified: QualifiedLeadRecord,
    hot_threshold: Optional[int] = None,
    warm_threshold: Optional[int] = None,
) -> ScoringResult:
    """Compute deterministic score using Python rules (never controlled by customer text)."""
    settings = get_settings()
    hot_cut = hot_threshold if hot_threshold is not None else settings.hot_threshold
    warm_cut = warm_threshold if warm_threshold is not None else settings.warm_threshold

    intent_pts, intent_msg = _score_purchase_intent(qualified.purchase_intent)
    budget_pts, budget_msg = _score_budget(qualified.budget, qualified.currency)
    urgency_pts, urgency_msg = _score_urgency(qualified.timeline_days)
    fit_pts, fit_msg = _score_requirement_fit(qualified.requirement_fit)

    total = intent_pts + budget_pts + urgency_pts + fit_pts

    if total >= hot_cut:
        classification = "Hot"
        next_action = "Assign to senior sales rep for immediate discovery call and proposal."
    elif total >= warm_cut:
        classification = "Warm"
        next_action = "Send structured follow-up requesting missing qualification details."
    else:
        classification = "Cold"
        next_action = "Add to low-priority nurture queue with educational resources."

    explanation = "; ".join([intent_msg, budget_msg, urgency_msg, fit_msg]) + f". Total: {total}/100 -> {classification}."

    return ScoringResult(
        parameter_scores=ParameterScores(
            purchase_intent=intent_pts,
            budget_suitability=budget_pts,
            urgency=urgency_pts,
            requirement_fit=fit_pts,
        ),
        total_score=total,
        classification=classification,  # type: ignore[arg-type]
        scoring_explanation=explanation,
        missing_information=qualified.missing_information,
        recommended_next_action=next_action,
        rubric_version=settings.scoring_rubric_version,
    )


def score_and_persist_lead(
    db: Session,
    lead: Lead,
    qualified: QualifiedLeadRecord,
) -> ScoringResult:
    """Calculate deterministic score, persist ScoringHistory, and update Lead."""
    result = compute_deterministic_score(qualified)

    history = ScoringHistory(
        lead_id=lead.lead_id,
        source_event_id=qualified.source_event_id,
        rubric_version=result.rubric_version,
        parameter_scores=result.parameter_scores.model_dump(),
        total_score=result.total_score,
        classification=result.classification,
        scoring_explanation=result.scoring_explanation,
        missing_information=result.missing_information,
        recommended_next_action=result.recommended_next_action,
    )
    db.add(history)

    lead.latest_score = result.total_score
    lead.classification = result.classification
    if lead.status not in {LeadStatus.HANDED_OVER.value, LeadStatus.OPTED_OUT.value}:
        lead.status = transition_lead_status(lead.status, LeadStatus.SCORED)
    db.commit()
    db.refresh(lead)
    return result
