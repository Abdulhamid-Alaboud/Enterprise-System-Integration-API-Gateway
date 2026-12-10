"""Pytest fixtures providing an isolated in-memory/temp SQLite database per test."""

import os
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("API_KEY", "test-api-key-2026")
os.environ.setdefault("ITSM_WEBHOOK_URL", "http://mock-itsm:8001/webhooks/itsm")

from app.database import Base, get_db
from app.main import app
from app.services.seed_service import seed_initial_inventory


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Create a fresh SQLite in-memory database for each test."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, class_=Session)
    Base.metadata.create_all(bind=engine)

    with TestingSessionLocal() as session:
        seed_initial_inventory(session)
        yield session

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired to the isolated test database."""

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def auth_headers() -> dict[str, str]:
    """Valid X-API-Key header matching test environment."""
    return {"X-API-Key": os.environ["API_KEY"]}
