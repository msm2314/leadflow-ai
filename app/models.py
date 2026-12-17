"""SQLAlchemy ORM models for LeadFlow AI."""

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.database import Base


def utcnow() -> datetime:
    """Return timezone-aware UTC now."""
    return datetime.now(timezone.utc)


class Lead(Base):
    """Canonical deduplicated lead record."""

    __tablename__ = "leads"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(String(64), unique=True, nullable=False, index=True)
    primary_source = Column(String(32), nullable=False)
    customer_name = Column(String(255), nullable=True)
    instagram_username = Column(String(128), nullable=True, index=True)
    email = Column(String(255), nullable=True, index=True)
    phone = Column(String(32), nullable=True, index=True)
    company_name = Column(String(255), nullable=True)
    requirement = Column(Text, nullable=True)
    budget = Column(Float, nullable=True)
    currency = Column(String(16), nullable=True)
    timeline_days = Column(Integer, nullable=True)
    purchase_intent = Column(String(32), nullable=True)
    requirement_fit = Column(String(32), nullable=True)
    missing_information = Column(JSON, default=list)
    clarifying_questions = Column(JSON, default=list)
    qualification_summary = Column(Text, nullable=True)
    supporting_evidence = Column(JSON, default=dict)
    extraction_confidence = Column(Float, nullable=True)
    suspicious_input_indicators = Column(JSON, default=list)

    latest_score = Column(Integer, nullable=True)
    classification = Column(String(32), nullable=True, index=True)
    status = Column(String(64), nullable=False, default="New", index=True)
    owner = Column(String(128), nullable=False, default="ai_agent")
    is_flagged = Column(Boolean, nullable=False, default=False)
    duplicate_count = Column(Integer, nullable=False, default=0)

    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    events = relationship("LeadEvent", back_populates="lead", cascade="all, delete-orphan")
    scores = relationship("ScoringHistory", back_populates="lead", cascade="all, delete-orphan")
    actions = relationship("ActionLog", back_populates="lead", cascade="all, delete-orphan")
    reviews = relationship("HumanReviewItem", back_populates="lead", cascade="all, delete-orphan")
    workflow_logs = relationship(
        "WorkflowExecutionLog", back_populates="lead", cascade="all, delete-orphan"
    )


class LeadEvent(Base):
    """Raw and normalized inbound webhook events (idempotent by source + source_event_id)."""

    __tablename__ = "lead_events"
    __table_args__ = (
        UniqueConstraint("source", "source_event_id", name="uq_source_event"),
    )

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(String(64), ForeignKey("leads.lead_id"), nullable=True, index=True)
    source = Column(String(32), nullable=False)
    source_event_id = Column(String(128), nullable=False, index=True)
    raw_payload = Column(JSON, nullable=False)
    normalized_message = Column(Text, nullable=True)
    is_duplicate_event = Column(Boolean, nullable=False, default=False)
    is_cross_source_duplicate = Column(Boolean, nullable=False, default=False)
    received_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    lead = relationship("Lead", back_populates="events")


class ScoringHistory(Base):
    """Audit trail of deterministic lead scoring runs."""

    __tablename__ = "scoring_history"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(String(64), ForeignKey("leads.lead_id"), nullable=False, index=True)
    source_event_id = Column(String(128), nullable=False)
    rubric_version = Column(String(32), nullable=False)
    parameter_scores = Column(JSON, nullable=False)
    total_score = Column(Integer, nullable=False)
    classification = Column(String(32), nullable=False)
    scoring_explanation = Column(Text, nullable=False)
    missing_information = Column(JSON, default=list)
    recommended_next_action = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    lead = relationship("Lead", back_populates="scores")


class ActionLog(Base):
    """Simulated action records and tasks with idempotency protection."""

    __tablename__ = "action_logs"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_action_idempotency"),
    )

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(String(64), ForeignKey("leads.lead_id"), nullable=False, index=True)
    source_event_id = Column(String(128), nullable=False)
    idempotency_key = Column(String(255), nullable=False)
    action_type = Column(String(64), nullable=False)
    classification = Column(String(32), nullable=True)
    priority = Column(String(32), nullable=False, default="medium")
    is_simulated = Column(Boolean, nullable=False, default=True)
    status = Column(String(32), nullable=False, default="executed_simulated")
    summary = Column(Text, nullable=False)
    draft_message = Column(Text, nullable=True)
    action_payload = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    lead = relationship("Lead", back_populates="actions")


class HumanReviewItem(Base):
    """Human-in-the-loop review queue for suspicious, uncertain, or conflicting leads."""

    __tablename__ = "human_review_queue"

    id = Column(Integer, primary_key=True, index=True)
    review_id = Column(String(64), unique=True, nullable=False, index=True)
    lead_id = Column(String(64), ForeignKey("leads.lead_id"), nullable=False, index=True)
    source_event_id = Column(String(128), nullable=False)
    reason = Column(Text, nullable=False)
    risk_level = Column(String(32), nullable=False, default="medium")
    suspicious_indicators = Column(JSON, default=list)
    conflicting_fields = Column(JSON, default=dict)
    raw_excerpt = Column(Text, nullable=True)
    status = Column(String(32), nullable=False, default="pending", index=True)
    reviewer = Column(String(128), nullable=True)
    decision_notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    decided_at = Column(DateTime(timezone=True), nullable=True)

    lead = relationship("Lead", back_populates="reviews")


class WorkflowExecutionLog(Base):
    """Execution trace of LangGraph workflow runs, stages, retries, and errors."""

    __tablename__ = "workflow_execution_logs"

    id = Column(Integer, primary_key=True, index=True)
    run_id = Column(String(64), unique=True, nullable=False, index=True)
    lead_id = Column(String(64), ForeignKey("leads.lead_id"), nullable=True, index=True)
    source = Column(String(32), nullable=False)
    source_event_id = Column(String(128), nullable=False)
    status = Column(String(32), nullable=False, default="running")
    current_stage = Column(String(64), nullable=False, default="capture")
    stages_completed = Column(JSON, default=list)
    stage_details = Column(JSON, default=dict)
    retry_count = Column(Integer, nullable=False, default=0)
    llm_mode_used = Column(String(32), nullable=True)
    prompt_version = Column(String(32), nullable=True)
    error_message = Column(Text, nullable=True)
    latency_ms = Column(Float, nullable=True)
    started_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    lead = relationship("Lead", back_populates="workflow_logs")
