"""Lead ingestion, listing, scoring, and history endpoints."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ActionLog, Lead, LeadEvent, ScoringHistory, WorkflowExecutionLog
from app.schemas import (
    InstagramLeadPayload,
    LeadOut,
    LeadProcessResponse,
    ScoringHistoryOut,
    WebsiteLeadPayload,
)
from app.services.status_machine import InvalidStatusTransitionError, LeadStatus, transition_lead_status
from app.workflow import run_lead_workflow

router = APIRouter(prefix="/api/leads", tags=["Leads"])


@router.post("/instagram", response_model=LeadProcessResponse, status_code=status.HTTP_201_CREATED)
def ingest_instagram_lead(
    payload: InstagramLeadPayload,
    db: Session = Depends(get_db),
) -> LeadProcessResponse:
    """Capture and process an Instagram-style lead webhook."""
    return run_lead_workflow(db=db, source="instagram", raw_payload=payload.model_dump(mode="json"))


@router.post("/website", response_model=LeadProcessResponse, status_code=status.HTTP_201_CREATED)
def ingest_website_lead(
    payload: WebsiteLeadPayload,
    db: Session = Depends(get_db),
) -> LeadProcessResponse:
    """Capture and process a Website-style lead webhook."""
    return run_lead_workflow(db=db, source="website", raw_payload=payload.model_dump(mode="json"))


@router.get("", response_model=list[LeadOut])
def list_leads(
    classification: Optional[str] = Query(default=None),
    source: Optional[str] = Query(default=None),
    lead_status: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[LeadOut]:
    """List leads with optional filtering and pagination."""
    query = db.query(Lead)
    if classification:
        query = query.filter(Lead.classification == classification)
    if source:
        query = query.filter(Lead.primary_source == source)
    if lead_status:
        query = query.filter(Lead.status == lead_status)
    leads = query.order_by(Lead.updated_at.desc()).offset(offset).limit(limit).all()
    return [LeadOut.model_validate(l) for l in leads]


@router.get("/{lead_id}", response_model=LeadOut)
def get_lead(lead_id: str, db: Session = Depends(get_db)) -> LeadOut:
    """Retrieve a single lead by lead_id."""
    lead = db.query(Lead).filter(Lead.lead_id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found")
    return LeadOut.model_validate(lead)


@router.get("/{lead_id}/score", response_model=ScoringHistoryOut)
def get_lead_latest_score(lead_id: str, db: Session = Depends(get_db)) -> ScoringHistoryOut:
    """Retrieve the latest scoring breakdown for a lead."""
    score = (
        db.query(ScoringHistory)
        .filter(ScoringHistory.lead_id == lead_id)
        .order_by(ScoringHistory.created_at.desc())
        .first()
    )
    if not score:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scoring record not found")
    return ScoringHistoryOut.model_validate(score)


@router.get("/{lead_id}/history")
def get_lead_history(lead_id: str, db: Session = Depends(get_db)) -> dict:
    """Retrieve full audit history (events, scores, actions, workflows) for a lead."""
    lead = db.query(Lead).filter(Lead.lead_id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found")

    events = db.query(LeadEvent).filter(LeadEvent.lead_id == lead_id).all()
    scores = db.query(ScoringHistory).filter(ScoringHistory.lead_id == lead_id).all()
    actions = db.query(ActionLog).filter(ActionLog.lead_id == lead_id).all()
    workflows = db.query(WorkflowExecutionLog).filter(WorkflowExecutionLog.lead_id == lead_id).all()

    return {
        "lead_id": lead_id,
        "events": [
            {
                "source": e.source,
                "source_event_id": e.source_event_id,
                "is_cross_source_duplicate": e.is_cross_source_duplicate,
                "received_at": e.received_at,
            }
            for e in events
        ],
        "scores": [ScoringHistoryOut.model_validate(s).model_dump() for s in scores],
        "actions": [
            {
                "action_type": a.action_type,
                "status": a.status,
                "priority": a.priority,
                "summary": a.summary,
                "draft_message": a.draft_message,
                "created_at": a.created_at,
            }
            for a in actions
        ],
        "workflows": [
            {
                "run_id": w.run_id,
                "status": w.status,
                "stages_completed": w.stages_completed,
                "retry_count": w.retry_count,
                "llm_mode_used": w.llm_mode_used,
                "latency_ms": w.latency_ms,
                "started_at": w.started_at,
            }
            for w in workflows
        ],
    }


@router.post("/{lead_id}/opt-out", response_model=LeadOut)
def opt_out_lead(lead_id: str, db: Session = Depends(get_db)) -> LeadOut:
    """Mark a lead as Opted-out, permanently blocking automated follow-ups."""
    lead = db.query(Lead).filter(Lead.lead_id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found")
    try:
        lead.status = transition_lead_status(lead.status, LeadStatus.OPTED_OUT)
    except InvalidStatusTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    db.commit()
    db.refresh(lead)
    return LeadOut.model_validate(lead)


@router.post("/{lead_id}/close", response_model=LeadOut)
def close_lead(lead_id: str, db: Session = Depends(get_db)) -> LeadOut:
    """Transition a lead to Closed status."""
    lead = db.query(Lead).filter(Lead.lead_id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found")
    try:
        lead.status = transition_lead_status(lead.status, LeadStatus.CLOSED)
    except InvalidStatusTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    db.commit()
    db.refresh(lead)
    return LeadOut.model_validate(lead)
