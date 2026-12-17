"""FastAPI application entry point for LeadFlow AI."""

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings
from app.database import init_db
from app.routes import actions, analytics, health, leads, reviews
from app.utils.logging_utils import configure_logging

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger("leadflow.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database tables on startup."""
    init_db()
    logger.info("LeadFlow AI started (env=%s, llm_mode=%s)", settings.app_env, settings.llm_mode)
    yield


app = FastAPI(
    title="LeadFlow AI",
    description=(
        "End-to-end agentic lead automation platform with LangGraph orchestration, "
        "Gemini structured qualification, deterministic scoring, deduplication, "
        "guardrails, and human-in-the-loop review."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(health.router)
app.include_router(leads.router)
app.include_router(actions.router)
app.include_router(reviews.router)
app.include_router(analytics.router)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return clean 422 JSON for malformed or invalid payloads."""
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": "Validation error", "errors": exc.errors()},
    )


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(_request: Request, exc: SQLAlchemyError) -> JSONResponse:
    """Centralized database error handler."""
    logger.error("Database error: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Database operation failed"},
    )


@app.exception_handler(Exception)
async def generic_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Catch-all exception handler avoiding stack trace leaks."""
    logger.exception("Unhandled error: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error"},
    )
