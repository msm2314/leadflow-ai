"""Health and readiness endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db

router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check() -> dict[str, str]:
    """Liveness probe."""
    settings = get_settings()
    return {"status": "healthy", "service": settings.app_name}


@router.get("/ready")
def readiness_check(db: Session = Depends(get_db)) -> dict[str, str | bool]:
    """Readiness probe verifying database connectivity and LLM mode."""
    settings = get_settings()
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database unavailable: {exc}",
        ) from exc

    return {
        "status": "ready",
        "database": "connected",
        "gemini_configured": settings.has_live_gemini_key,
        "llm_mode": settings.llm_mode,
    }
