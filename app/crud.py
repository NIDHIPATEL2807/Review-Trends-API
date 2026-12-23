"""Query logic. The central idea: only the LATEST version per review_id counts.

A single logical review is identified by `review_id`; ReviewHistory holds one
row per edit. For every calculation we first reduce the table to the newest row
per review_id (max created_at, tie-broken by larger id = newer version).
"""

import base64
import binascii
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.config import settings
from app.models import Category, ReviewHistory


def _latest_versions_subquery():
    """Subquery yielding exactly one (the latest) ReviewHistory row per review_id.

    Uses ROW_NUMBER() partitioned by review_id, ordered by created_at DESC then
    id DESC so the newest version wins (id breaks created_at ties).
    """
    rn = func.row_number().over(
        partition_by=ReviewHistory.review_id,
        order_by=(ReviewHistory.created_at.desc(), ReviewHistory.id.desc()),
    ).label("rn")

    ranked = select(ReviewHistory, rn).subquery()
    latest = aliased(ReviewHistory, ranked)
    # Wrap so callers get a clean selectable of just the latest rows.
    return latest, ranked


def get_trends(db: Session, limit: int = 5) -> list[dict]:
    """Top `limit` categories by average stars of their latest-version reviews."""
    _, ranked = _latest_versions_subquery()

    stmt = (
        select(
            Category.id,
            Category.name,
            Category.description,
            func.avg(ranked.c.stars).label("average_stars"),
            func.count(ranked.c.id).label("total_reviews"),
        )
        .join(Category, Category.id == ranked.c.category_id)
        .where(ranked.c.rn == 1)
        .group_by(Category.id, Category.name, Category.description)
        .order_by(func.avg(ranked.c.stars).desc())
        .limit(limit)
    )

    rows = db.execute(stmt).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "description": r.description,
            "average_stars": round(float(r.average_stars), 2),
            "total_reviews": int(r.total_reviews),
        }
        for r in rows
    ]


# ── Cursor helpers (keyset pagination on created_at, id) ─────────────────────


def encode_cursor(created_at: datetime, review_pk: int) -> str:
    raw = f"{created_at.isoformat()}|{review_pk}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def decode_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
        created_str, pk_str = raw.rsplit("|", 1)
        return datetime.fromisoformat(created_str), int(pk_str)
    except (binascii.Error, ValueError, UnicodeDecodeError) as exc:
        raise ValueError("Invalid cursor") from exc


def get_reviews_by_category(
    db: Session,
    category_id: int,
    cursor: str | None = None,
    page_size: int | None = None,
) -> tuple[list[ReviewHistory], str | None]:
    """Latest-version reviews for a category, newest first, cursor paginated.

    Returns (rows, next_cursor). next_cursor is None when there are no more pages.
    """
    page_size = page_size or settings.page_size
    _, ranked = _latest_versions_subquery()

    stmt = (
        select(ranked)
        .where(ranked.c.rn == 1)
        .where(ranked.c.category_id == category_id)
    )

    # Keyset seek: everything strictly "older" than the cursor position.
    if cursor:
        c_created, c_id = decode_cursor(cursor)
        stmt = stmt.where(
            (ranked.c.created_at < c_created)
            | ((ranked.c.created_at == c_created) & (ranked.c.id < c_id))
        )

    stmt = stmt.order_by(ranked.c.created_at.desc(), ranked.c.id.desc()).limit(
        page_size + 1  # fetch one extra to know if there's a next page
    )

    rows = db.execute(stmt).all()
    # Each row is a Row of ranked columns; map to ReviewHistory-like objects.
    reviews = [_row_to_review(r) for r in rows]

    next_cursor = None
    if len(reviews) > page_size:
        reviews = reviews[:page_size]
        last = reviews[-1]
        next_cursor = encode_cursor(last.created_at, last.id)

    return reviews, next_cursor


def _row_to_review(row) -> ReviewHistory:
    """Build a transient ReviewHistory from a ranked-subquery row."""
    r = ReviewHistory(
        id=row.id,
        text=row.text,
        stars=row.stars,
        review_id=row.review_id,
        tone=row.tone,
        sentiment=row.sentiment,
        category_id=row.category_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )
    return r


def persist_tone_sentiment(
    db: Session, review_id_pk: int, tone: str, sentiment: str
) -> None:
    """Write back LLM-computed tone/sentiment so it's only computed once."""
    obj = db.get(ReviewHistory, review_id_pk)
    if obj is not None:
        obj.tone = tone
        obj.sentiment = sentiment
        db.commit()
