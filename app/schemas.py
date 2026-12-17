"""Pydantic schemas for API requests, responses, and structured LLM outputs."""

from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------------------------------------------------------------------------
# Inbound Webhook Schemas
# ---------------------------------------------------------------------------

class InstagramLeadPayload(BaseModel):
    """Instagram-style webhook payload."""

    event_id: str = Field(..., min_length=1, max_length=128)
    username: str = Field(..., min_length=1, max_length=128)
    message: str = Field(..., min_length=1, max_length=4000)
    timestamp: Optional[datetime] = None


class WebsiteLeadPayload(BaseModel):
    """Website contact-form webhook payload."""

    event_id: str = Field(..., min_length=1, max_length=128)
    name: Optional[str] = Field(default=None, max_length=255)
    email: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=32)
    company: Optional[str] = Field(default=None, max_length=255)
    requirement: str = Field(..., min_length=1, max_length=4000)
    budget: Optional[float] = Field(default=None, ge=0, le=1_000_000_000)
    currency: Optional[str] = Field(default=None, max_length=16)
    timeline: Optional[str] = Field(default=None, max_length=128)
    timestamp: Optional[datetime] = None


class NormalizedCaptureData(BaseModel):
    """Unified internal representation produced by Capture Agent."""

    source: Literal["instagram", "website"]
    source_event_id: str
    customer_name: Optional[str] = None
    instagram_username: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    company_name: Optional[str] = None
    raw_message: str
    explicit_budget: Optional[float] = None
    explicit_currency: Optional[str] = None
    explicit_timeline: Optional[str] = None
    timestamp: datetime
    raw_payload: dict[str, Any]


# ---------------------------------------------------------------------------
# Qualification & Guardrail Schemas
# ---------------------------------------------------------------------------

class LLMQualificationOutput(BaseModel):
    """Structured output expected from the Qualification LLM call."""

    customer_name: Optional[str] = None
    instagram_username: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    company_name: Optional[str] = None
    requirement: Optional[str] = None
    budget: Optional[float] = Field(default=None, ge=0, le=1_000_000_000)
    currency: Optional[str] = None
    timeline_days: Optional[int] = Field(default=None, ge=1, le=3650)
    purchase_intent: Literal["high", "medium", "low", "unclear"] = "unclear"
    requirement_fit: Literal["strong", "moderate", "weak", "unknown"] = "unknown"
    missing_information: list[str] = Field(default_factory=list)
    clarifying_questions: list[str] = Field(default_factory=list)
    qualification_summary: str = Field(default="", max_length=1000)
    supporting_evidence: dict[str, str] = Field(default_factory=dict)
    extraction_confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    suspicious_input_indicators: list[str] = Field(default_factory=list)

    @field_validator("customer_name", "company_name", "requirement", "currency", mode="before")
    @classmethod
    def _strip_empty_strings(cls, v: Any) -> Any:
        if isinstance(v, str):
            s = v.strip()
            return s if s else None
        return v


class QualifiedLeadRecord(BaseModel):
    """Validated and normalized qualification output."""

    lead_id: str
    source: str
    source_event_id: str
    customer_name: Optional[str] = None
    instagram_username: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    company_name: Optional[str] = None
    requirement: Optional[str] = None
    budget: Optional[float] = None
    currency: Optional[str] = None
    timeline_days: Optional[int] = None
    purchase_intent: Literal["high", "medium", "low", "unclear"] = "unclear"
    requirement_fit: Literal["strong", "moderate", "weak", "unknown"] = "unknown"
    missing_information: list[str] = Field(default_factory=list)
    clarifying_questions: list[str] = Field(default_factory=list)
    qualification_summary: str = ""
    supporting_evidence: dict[str, str] = Field(default_factory=dict)
    extraction_confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    suspicious_input_indicators: list[str] = Field(default_factory=list)
    invalid_fields: list[str] = Field(default_factory=list)
    llm_mode_used: str = "offline"
    timestamp: datetime


class GuardrailResult(BaseModel):
    """Result from defense-in-depth guardrail inspection."""

    is_suspicious: bool = False
    is_opt_out: bool = False
    is_sensitive_or_human_request: bool = False
    should_escalate: bool = False
    risk_level: Literal["none", "low", "medium", "high"] = "none"
    reasons: list[str] = Field(default_factory=list)
    matched_patterns: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Scoring & Action Schemas
# ---------------------------------------------------------------------------

class ParameterScores(BaseModel):
    """Breakdown of deterministic scoring parameters (max 100)."""

    purchase_intent: int = Field(..., ge=0, le=30)
    budget_suitability: int = Field(..., ge=0, le=25)
    urgency: int = Field(..., ge=0, le=25)
    requirement_fit: int = Field(..., ge=0, le=20)


class ScoringResult(BaseModel):
    """Output of the deterministic Scoring Agent."""

    parameter_scores: ParameterScores
    total_score: int = Field(..., ge=0, le=100)
    classification: Literal["Hot", "Warm", "Cold"]
    scoring_explanation: str
    missing_information: list[str] = Field(default_factory=list)
    recommended_next_action: str
    rubric_version: str


# ---------------------------------------------------------------------------
# API Response Schemas
# ---------------------------------------------------------------------------

class ActionLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: str
    source_event_id: str
    action_type: str
    classification: Optional[str] = None
    priority: str
    is_simulated: bool
    status: str
    summary: str
    draft_message: Optional[str] = None
    action_payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ScoringHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: str
    source_event_id: str
    rubric_version: str
    parameter_scores: dict[str, Any]
    total_score: int
    classification: str
    scoring_explanation: str
    missing_information: list[str] = Field(default_factory=list)
    recommended_next_action: str
    created_at: datetime


class HumanReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    review_id: str
    lead_id: str
    source_event_id: str
    reason: str
    risk_level: str
    suspicious_indicators: list[str] = Field(default_factory=list)
    conflicting_fields: dict[str, Any] = Field(default_factory=dict)
    raw_excerpt: Optional[str] = None
    status: str
    reviewer: Optional[str] = None
    decision_notes: Optional[str] = None
    created_at: datetime
    decided_at: Optional[datetime] = None


class ReviewDecisionRequest(BaseModel):
    reviewer: str = Field(default="admin", min_length=1, max_length=128)
    notes: Optional[str] = Field(default=None, max_length=1000)


class LeadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    lead_id: str
    primary_source: str
    customer_name: Optional[str] = None
    instagram_username: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    company_name: Optional[str] = None
    requirement: Optional[str] = None
    budget: Optional[float] = None
    currency: Optional[str] = None
    timeline_days: Optional[int] = None
    purchase_intent: Optional[str] = None
    requirement_fit: Optional[str] = None
    missing_information: list[str] = Field(default_factory=list)
    clarifying_questions: list[str] = Field(default_factory=list)
    qualification_summary: Optional[str] = None
    supporting_evidence: dict[str, Any] = Field(default_factory=dict)
    extraction_confidence: Optional[float] = None
    suspicious_input_indicators: list[str] = Field(default_factory=list)
    latest_score: Optional[int] = None
    classification: Optional[str] = None
    status: str
    owner: str = "ai_agent"
    is_flagged: bool
    duplicate_count: int
    created_at: datetime
    updated_at: datetime


class WorkflowExecutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    run_id: str
    lead_id: Optional[str] = None
    source: str
    source_event_id: str
    status: str
    current_stage: str
    stages_completed: list[str] = Field(default_factory=list)
    stage_details: dict[str, Any] = Field(default_factory=dict)
    retry_count: int
    llm_mode_used: Optional[str] = None
    prompt_version: Optional[str] = None
    error_message: Optional[str] = None
    latency_ms: Optional[float] = None
    started_at: datetime
    completed_at: Optional[datetime] = None


class LeadProcessResponse(BaseModel):
    run_id: str
    lead_id: str
    source: str
    source_event_id: str
    status: str
    is_duplicate_event: bool = False
    is_cross_source_duplicate: bool = False
    classification: Optional[str] = None
    total_score: Optional[int] = None
    scoring: Optional[ScoringResult] = None
    actions_created: list[ActionLogOut] = Field(default_factory=list)
    review_id: Optional[str] = None
    escalation_reason: Optional[str] = None
    llm_mode_used: str = "offline"


class AnalyticsOut(BaseModel):
    total_leads: int
    hot_leads: int
    warm_leads: int
    cold_leads: int
    pending_reviews: int
    total_reviews: int
    duplicate_events: int
    cross_source_duplicates: int
    total_actions: int
    source_distribution: dict[str, int]
    classification_distribution: dict[str, int]
    status_distribution: dict[str, int]
