"""Analytics and workflow execution trace endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ActionLog, HumanReviewItem, Lead, LeadEvent, WorkflowExecutionLog
from app.schemas import AnalyticsOut, WorkflowExecutionOut

router = APIRouter(prefix="/api", tags=["Analytics"])


@router.get("/analytics", response_model=AnalyticsOut)
def get_analytics(db: Session = Depends(get_db)) -> AnalyticsOut:
    """Compute live analytics from SQLite records."""
    total_leads = db.query(func.count(Lead.id)).scalar() or 0
    hot_leads = db.query(func.count(Lead.id)).filter(Lead.classification == "Hot").scalar() or 0
    warm_leads = db.query(func.count(Lead.id)).filter(Lead.classification == "Warm").scalar() or 0
    cold_leads = db.query(func.count(Lead.id)).filter(Lead.classification == "Cold").scalar() or 0

    pending_reviews = (
        db.query(func.count(HumanReviewItem.id))
        .filter(HumanReviewItem.status == "pending")
        .scalar()
        or 0
    )
    total_reviews = db.query(func.count(HumanReviewItem.id)).scalar() or 0

    duplicate_events = (
        db.query(func.coalesce(func.sum(Lead.duplicate_count), 0)).scalar() or 0
    )
    cross_source_duplicates = (
        db.query(func.count(LeadEvent.id))
        .filter(LeadEvent.is_cross_source_duplicate.is_(True))
        .scalar()
        or 0
    )
    total_actions = db.query(func.count(ActionLog.id)).scalar() or 0

    src_rows = db.query(Lead.primary_source, func.count(Lead.id)).group_by(Lead.primary_source).all()
    cls_rows = db.query(Lead.classification, func.count(Lead.id)).group_by(Lead.classification).all()
    status_rows = db.query(Lead.status, func.count(Lead.id)).group_by(Lead.status).all()

    return AnalyticsOut(
        total_leads=total_leads,
        hot_leads=hot_leads,
        warm_leads=warm_leads,
        cold_leads=cold_leads,
        pending_reviews=pending_reviews,
        total_reviews=total_reviews,
        duplicate_events=int(duplicate_events),
        cross_source_duplicates=cross_source_duplicates,
        total_actions=total_actions,
        source_distribution={k or "unknown": v for k, v in src_rows},
        classification_distribution={k or "Unclassified": v for k, v in cls_rows},
        status_distribution={k or "unknown": v for k, v in status_rows},
    )


@router.get("/workflows", response_model=list[WorkflowExecutionOut])
def list_workflow_executions(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[WorkflowExecutionOut]:
    """List recent LangGraph workflow execution logs."""
    rows = (
        db.query(WorkflowExecutionLog)
        .order_by(WorkflowExecutionLog.started_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [WorkflowExecutionOut.model_validate(r) for r in rows]
