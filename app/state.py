"""Explicit LangGraph state definition for LeadFlow AI workflow."""

from typing import Any, Optional, TypedDict

from app.schemas import (
    ActionLogOut,
    GuardrailResult,
    NormalizedCaptureData,
    QualifiedLeadRecord,
    ScoringResult,
)


class LeadWorkflowState(TypedDict, total=False):
    """State passed across LangGraph nodes."""

    run_id: str
    source: str
    raw_payload: dict[str, Any]
    prompt_version: Optional[str]

    captured: Optional[NormalizedCaptureData]
    qualified: Optional[QualifiedLeadRecord]
    guardrail: Optional[GuardrailResult]

    lead_id: Optional[str]
    is_duplicate_event: bool
    is_cross_source_duplicate: bool
    conflicting_fields: dict[str, Any]

    scoring: Optional[ScoringResult]
    actions_created: list[ActionLogOut]
    review_id: Optional[str]
    escalation_reason: Optional[str]

    stages_completed: list[str]
    stage_details: dict[str, Any]
    current_stage: str
    retry_count: int
    llm_mode_used: str
    error_message: Optional[str]
    status: str
