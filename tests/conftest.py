"""Shared pytest fixtures.

Tests run against a fresh in-memory SQLite database (fast, no Postgres/Redis
needed). We insert rows with EXPLICIT ids and created_at values so every
assertion is precise and deterministic.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.routers.reviews as reviews_router
from app import models  # noqa: F401  (registers tables on Base.metadata)
from app.database import Base, get_db
from app.main import app


@pytest.fixture
def engine():
    """One in-memory SQLite DB per test, shared via a single connection."""
    eng = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,  # keep ONE connection so :memory: persists
    )
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)


@pytest.fixture
def db_session(engine):
    """A session for arranging data and asserting directly against the DB."""
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client(engine, monkeypatch):
    """A FastAPI test client wired to the same in-memory DB.

    - Overrides the DB dependency to use the test engine.
    - Stubs the Celery log task so no Redis is needed.
    - Stubs the LLM so no network call happens (returns a fixed mood).
    """
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    # Don't talk to Redis during tests.
    monkeypatch.setattr(reviews_router.log_access, "delay", lambda *a, **k: None)
    # Don't talk to Groq during tests; return a deterministic mood.
    monkeypatch.setattr(
        reviews_router, "infer_tone_sentiment", lambda text, stars: ("calm", "neutral")
    )

    with TestClient(app) as c:
        yield c

    app.dependency_overrides.clear()


# ── Small helpers to build data ──────────────────────────────────────────────


def make_category(db, cid: int, name: str):
    cat = models.Category(id=cid, name=name, description=f"{name} description")
    db.add(cat)
    db.commit()
    return cat


def make_review(db, rid, review_id, stars, category_id, created_at,
                tone="happy", sentiment="positive", text="sample"):
    """Insert one ReviewHistory row (one version of a review)."""
    row = models.ReviewHistory(
        id=rid,
        review_id=review_id,
        stars=stars,
        text=text,
        category_id=category_id,
        created_at=created_at,
        updated_at=created_at,
        tone=tone,
        sentiment=sentiment,
    )
    db.add(row)
    db.commit()
    return row
