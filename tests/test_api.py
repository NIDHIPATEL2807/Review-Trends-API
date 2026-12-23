"""Tests for the HTTP endpoints via FastAPI's TestClient.

The client fixture stubs Redis (Celery) and the LLM, so these run offline.
"""

from datetime import datetime

from app import models
from tests.conftest import make_category, make_review


def test_trends_endpoint_shape_and_order(client, db_session):
    make_category(db_session, 1, "Alpha")
    make_category(db_session, 2, "Beta")
    make_review(db_session, 1, "rev-1", 10, 1, datetime(2026, 1, 1))
    make_review(db_session, 2, "rev-2", 4, 2, datetime(2026, 1, 2))

    resp = client.get("/reviews/trends")

    assert resp.status_code == 200
    data = resp.json()
    assert [c["name"] for c in data] == ["Alpha", "Beta"]   # avg desc
    # each entry has exactly the required fields
    assert set(data[0]) == {"id", "name", "description", "average_stars", "total_reviews"}


def test_reviews_endpoint_returns_items_and_cursor(client, db_session):
    make_category(db_session, 1, "Alpha")
    for i in range(1, 17):  # 16 reviews -> first page 15 + a next_cursor
        make_review(db_session, i, f"rev-{i:02d}", 5, 1, datetime(2026, 1, i))

    resp = client.get("/reviews/?category_id=1")

    assert resp.status_code == 200
    body = resp.json()
    assert len(body["items"]) == 15
    assert body["next_cursor"] is not None
    # required fields on each review
    assert set(body["items"][0]) == {
        "id", "text", "stars", "review_id", "created_at",
        "tone", "sentiment", "category_id",
    }


def test_unknown_category_returns_404(client):
    resp = client.get("/reviews/?category_id=9999")
    assert resp.status_code == 404


def test_invalid_cursor_returns_400(client, db_session):
    make_category(db_session, 1, "Alpha")
    # "YWJj" is valid base64 ("abc") but has no "<created_at>|<id>" structure,
    # so decoding it must be rejected as an invalid cursor.
    resp = client.get("/reviews/", params={"category_id": 1, "cursor": "YWJj"})
    assert resp.status_code == 400


def test_llm_fills_null_tone_sentiment_and_persists(client, db_session):
    """Null tone/sentiment get filled (by the stubbed LLM) and saved back."""
    make_category(db_session, 1, "Alpha")
    make_review(db_session, 1, "rev-1", 5, 1, datetime(2026, 1, 1),
                tone=None, sentiment=None)

    resp = client.get("/reviews/?category_id=1")
    item = resp.json()["items"][0]

    # the stub returns ("calm", "neutral")
    assert item["tone"] == "calm"
    assert item["sentiment"] == "neutral"

    # and it was persisted to the DB, so it won't be recomputed next time
    db_session.expire_all()
    saved = db_session.get(models.ReviewHistory, 1)
    assert saved.tone == "calm"
    assert saved.sentiment == "neutral"


def test_existing_mood_is_not_overwritten(client, db_session):
    """If tone/sentiment already exist, the LLM stub must NOT replace them."""
    make_category(db_session, 1, "Alpha")
    make_review(db_session, 1, "rev-1", 5, 1, datetime(2026, 1, 1),
                tone="ecstatic", sentiment="positive")

    resp = client.get("/reviews/?category_id=1")
    item = resp.json()["items"][0]

    assert item["tone"] == "ecstatic"        # unchanged, not "calm"
    assert item["sentiment"] == "positive"
