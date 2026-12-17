"""FastAPI dependencies for authentication and shared services."""

from fastapi import Header, HTTPException, status

from app.config import get_settings


def require_admin_key(x_admin_key: str | None = Header(default=None, alias="X-Admin-Key")) -> str:
    """Verify the admin API key for human review and administrative endpoints."""
    settings = get_settings()
    if not x_admin_key or x_admin_key != settings.admin_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Admin-Key header",
        )
    return x_admin_key
