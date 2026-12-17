"""Human-in-the-loop review endpoints (protected by admin key)."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_admin_key
from app.models import HumanReviewItem
from app.schemas import HumanReviewOut, ReviewDecisionRequest
from app.services.review_service import decide_review_item

router = APIRouter(prefix="/api/reviews", tags=["Human Review"])


@router.get("", response_model=list[HumanReviewOut])
def list_reviews(
    review_status: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[HumanReviewOut]:
    """List human review queue items."""
    query = db.query(HumanReviewItem)
    if review_status:
        query = query.filter(HumanReviewItem.status == review_status)
    items = query.order_by(HumanReviewItem.created_at.desc()).offset(offset).limit(limit).all()
    return [HumanReviewOut.model_validate(r) for r in items]


@router.post("/{review_id}/approve", response_model=HumanReviewOut)
def approve_review(
    review_id: str,
    body: ReviewDecisionRequest,
    _admin: str = Depends(require_admin_key),
    db: Session = Depends(get_db),
) -> HumanReviewOut:
    """Approve a pending human review item (requires X-Admin-Key)."""
    try:
        item = decide_review_item(
            db=db,
            review_id=review_id,
            decision="approved",
            reviewer=body.reviewer,
            notes=body.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review item not found")
    return HumanReviewOut.model_validate(item)


@router.post("/{review_id}/reject", response_model=HumanReviewOut)
def reject_review(
    review_id: str,
    body: ReviewDecisionRequest,
    _admin: str = Depends(require_admin_key),
    db: Session = Depends(get_db),
) -> HumanReviewOut:
    """Reject a pending human review item (requires X-Admin-Key)."""
    try:
        item = decide_review_item(
            db=db,
            review_id=review_id,
            decision="rejected",
            reviewer=body.reviewer,
            notes=body.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review item not found")
    return HumanReviewOut.model_validate(item)
