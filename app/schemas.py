"""Pydantic response models."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CategoryTrend(BaseModel):
    """One entry in GET /reviews/trends."""

    id: int
    name: str
    description: str
    average_stars: float
    total_reviews: int


class ReviewOut(BaseModel):
    """One review (latest version) in GET /reviews/?category_id=..."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str | None
    stars: int
    review_id: str
    created_at: datetime
    tone: str | None
    sentiment: str | None
    category_id: int


class ReviewPage(BaseModel):
    """Cursor-paginated page of reviews."""

    items: list[ReviewOut]
    next_cursor: str | None
