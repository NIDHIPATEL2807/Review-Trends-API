"""SQLAlchemy models matching the assignment schema exactly."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Category(Base):
    __tablename__ = "category"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")

    reviews: Mapped[list["ReviewHistory"]] = relationship(back_populates="category")


class ReviewHistory(Base):
    __tablename__ = "review_history"
    __table_args__ = (
        # stars must be between 1 and 10 (assignment rule)
        CheckConstraint("stars >= 1 AND stars <= 10", name="ck_review_stars_range"),
        # core access patterns: latest-version-per-review, filter by category, sort by time
        Index("ix_review_history_review_id", "review_id"),
        Index("ix_review_history_category_id", "category_id"),
        Index("ix_review_history_created_at", "created_at"),
        Index("ix_review_history_review_created", "review_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    text: Mapped[str | None] = mapped_column(String, nullable=True)
    stars: Mapped[int] = mapped_column(nullable=False)
    # NOT unique: same review_id == same logical review, one row per version
    review_id: Mapped[str] = mapped_column(String(255), nullable=False)
    tone: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sentiment: Mapped[str | None] = mapped_column(String(255), nullable=True)
    category_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("category.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    category: Mapped["Category"] = relationship(back_populates="reviews")


class AccessLog(Base):
    __tablename__ = "access_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    text: Mapped[str] = mapped_column(String, nullable=False)
    # extra convenience timestamp (not in PDF spec) so logs are orderable
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
