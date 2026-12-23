"""Review endpoints: trends + category listing."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app import crud
from app.database import get_db
from app.models import Category
from app.llm import infer_tone_sentiment
from app.schemas import CategoryTrend, ReviewOut, ReviewPage
from app.tasks import log_access

router = APIRouter(prefix="/reviews", tags=["reviews"])


@router.get("/trends", response_model=list[CategoryTrend])
def reviews_trends(db: Session = Depends(get_db)) -> list[CategoryTrend]:
    """Top 5 categories by average stars (latest version per review)."""
    trends = crud.get_trends(db, limit=5)

    # Fire-and-forget access log via Celery; response does NOT wait.
    log_access.delay("GET /reviews/trends")

    return [CategoryTrend(**t) for t in trends]


@router.get("/", response_model=ReviewPage)
def reviews_by_category(
    category_id: int = Query(..., description="Category to list reviews for"),
    cursor: str | None = Query(None, description="Opaque pagination cursor"),
    db: Session = Depends(get_db),
) -> ReviewPage:
    """All latest-version reviews for a category, newest first, 15 per page."""
    if db.get(Category, category_id) is None:
        raise HTTPException(status_code=404, detail="Category not found")

    try:
        reviews, next_cursor = crud.get_reviews_by_category(
            db, category_id=category_id, cursor=cursor
        )
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid cursor")

    items: list[ReviewOut] = []
    for r in reviews:
        tone, sentiment = r.tone, r.sentiment
        # If either is missing, infer via LLM and persist so it's computed once.
        if tone is None or sentiment is None:
            tone, sentiment = infer_tone_sentiment(r.text, r.stars)
            crud.persist_tone_sentiment(db, r.id, tone, sentiment)
        items.append(
            ReviewOut(
                id=r.id,
                text=r.text,
                stars=r.stars,
                review_id=r.review_id,
                created_at=r.created_at,
                tone=tone,
                sentiment=sentiment,
                category_id=r.category_id,
            )
        )

    # Fire-and-forget access log via Celery; response does NOT wait.
    log_access.delay(f"GET /reviews/?category_id={category_id}")

    return ReviewPage(items=items, next_cursor=next_cursor)
