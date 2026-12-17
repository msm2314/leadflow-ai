"""Shared pytest fixtures for isolated SQLite database and FastAPI TestClient."""

import os
from collections.abc import Generator
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

os.environ.setdefault("LLM_MODE", "offline")
os.environ.setdefault("ADMIN_API_KEY", "test-admin-key")

from app.config import get_settings
from app.database import create_db_engine, get_db, init_db
from app.main import app


@pytest.fixture()
def db_session(tmp_path) -> Generator[Session, None, None]:
    """Provide a fresh isolated SQLite database session per test."""
    db_file = tmp_path / "test_leadflow.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    init_db(engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session: Session, monkeypatch) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to the isolated test DB."""
    monkeypatch.setenv("LLM_MODE", "offline")
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-key")
    get_settings.cache_clear()

    def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    get_settings.cache_clear()
