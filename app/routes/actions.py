"""Action log endpoints."""

from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ActionLog
from app.schemas import ActionLogOut

router = APIRouter(prefix="/api/actions", tags=["Actions"])


@router.get("", response_model=list[ActionLogOut])
def list_actions(
    lead_id: Optional[str] = Query(default=None),
    action_type: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[ActionLogOut]:
    """List simulated action logs with optional filtering and pagination."""
    query = db.query(ActionLog)
    if lead_id:
        query = query.filter(ActionLog.lead_id == lead_id)
    if action_type:
        query = query.filter(ActionLog.action_type == action_type)
    items = query.order_by(ActionLog.created_at.desc()).offset(offset).limit(limit).all()
    return [ActionLogOut.model_validate(a) for a in items]
