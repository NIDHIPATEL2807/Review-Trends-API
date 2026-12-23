"""Seed sample data so the endpoints are demonstrable.

Creates categories and reviews that exercise both the happy path AND edge cases:
- several review_ids have MULTIPLE versions at different created_at (to prove
  that only the latest version is counted),
- a review whose LATEST version flips the rating (v1=10 happy, v2=1 angry) to
  prove averages/listings use the newest version, not the old one,
- two versions sharing the exact same created_at (to prove the id tie-breaker),
- boundary star values (1 and 10),
- rows with null tone/sentiment, including null text (to exercise the LLM path
  and its stars-based fallback),
- unicode/emoji text (to prove storage handles it),
- one category with ZERO reviews (to prove it's excluded from /trends),
- enough reviews in one category to show pagination (>15).

Reproducible: uses a fixed random seed so every run produces the same data.

Run:  python seed.py
"""

import random
from datetime import datetime, timedelta

from sqlalchemy import text as sa_text

from app.database import SessionLocal, engine, Base
from app.models import Category, ReviewHistory

# Make sure tables exist even if alembic hasn't been run yet.
Base.metadata.create_all(bind=engine)

# Fixed seed => same data every run => reproducible demos/tests.
random.seed(42)

CATEGORIES = [
    ("Streaming Quality", "Playback, buffering and resolution feedback"),
    ("Content Library", "Breadth and freshness of available titles"),
    ("User Interface", "App navigation and discovery experience"),
    ("Pricing", "Subscription plans and value for money"),
    ("Customer Support", "Help, refunds and responsiveness"),
    ("Downloads", "Offline viewing experience"),
    ("Live Events", "Sports and concert live-streaming (intentionally EMPTY)"),
]

# Texts paired with a rough sentiment so pre-filled moods actually make sense.
POSITIVE_TEXTS = [
    "Absolutely love the new interface, so smooth!",
    "Support resolved my issue in minutes, great team.",
    "Picture quality is stunning in 4K.",
    "The recommendations are spot on lately.",
    "Best streaming experience I've had, worth every penny! 🎉",
]
NEGATIVE_TEXTS = [
    "Buffering constantly even on fast wifi, frustrating.",
    "Too expensive for what you get.",
    "Downloads keep expiring too fast.",
    "Cancelled after the price hike.",
    "App crashes every time I open live events. 😡",
]
NEUTRAL_TEXTS = [
    "Decent selection but missing a lot of classics.",
    "It's okay, does the job.",
    None,  # null text -> LLM path must fall back to a stars-only heuristic
]


def _text_and_meta(stars: int) -> tuple[str | None, str | None, str | None]:
    """Pick a text that matches the rating, and sometimes a matching mood.

    Returns (text, tone, sentiment). tone/sentiment are None ~40% of the time so
    the LLM enrichment path gets exercised. When present, they MATCH the stars
    (no more "1-star but enthusiastic/positive" nonsense).
    """
    if stars >= 7:
        text = random.choice(POSITIVE_TEXTS)
        mood = ("satisfied", "positive")
    elif stars <= 4:
        text = random.choice(NEGATIVE_TEXTS)
        mood = ("frustrated", "negative")
    else:
        text = random.choice(NEUTRAL_TEXTS)
        mood = ("neutral", "neutral")

    # ~40% left blank so the API has to compute tone/sentiment.
    if random.random() < 0.4:
        return text, None, None
    return text, mood[0], mood[1]


def run() -> None:
    db = SessionLocal()
    try:
        # Clean slate for repeatable seeding. TRUNCATE ... RESTART IDENTITY resets
        # the auto-increment counters so categories always get ids 1, 2, 3...
        # (CASCADE clears the dependent review_history rows too).
        db.execute(
            sa_text("TRUNCATE category, review_history, access_log RESTART IDENTITY CASCADE")
        )
        db.commit()

        categories = []
        for name, desc in CATEGORIES:
            c = Category(name=name, description=desc)
            db.add(c)
            categories.append(c)
        db.flush()  # assign ids

        base_time = datetime(2026, 1, 1, 12, 0, 0)
        review_counter = 0

        # ── Random bulk data ────────────────────────────────────────────────
        # Last category ("Live Events") is left EMPTY on purpose.
        populated = categories[:-1]
        for ci, cat in enumerate(populated):
            # First category gets 20 reviews to demonstrate pagination (>15).
            n_reviews = 20 if ci == 0 else random.randint(4, 9)

            for _ in range(n_reviews):
                review_counter += 1
                rid = f"rev-{review_counter:04d}"
                n_versions = random.randint(1, 3)  # 1-3 edits per review
                for v in range(n_versions):
                    stars = random.randint(1, 10)
                    text, tone, sentiment = _text_and_meta(stars)
                    created = base_time + timedelta(days=review_counter, hours=v * 3)
                    db.add(
                        ReviewHistory(
                            text=text,
                            stars=stars,
                            review_id=rid,
                            tone=tone,
                            sentiment=sentiment,
                            category_id=cat.id,
                            created_at=created,
                            updated_at=created,
                        )
                    )

        # ── Hand-crafted EDGE CASES (all in category 1) ─────────────────────
        cat1 = categories[0].id
        edge_base = base_time + timedelta(days=500)  # far in the future = newest

        # Edge 1: latest version FLIPS the rating. v1 was a 10 (happy), the
        # newer v2 is a 1 (angry). The API must use the 1, not the 10.
        db.add(ReviewHistory(
            text="Loved it at launch, everything was perfect!",
            stars=10, review_id="rev-flip", tone="satisfied", sentiment="positive",
            category_id=cat1, created_at=edge_base, updated_at=edge_base,
        ))
        db.add(ReviewHistory(
            text="Latest update ruined it, totally unusable now.",
            stars=1, review_id="rev-flip", tone=None, sentiment=None,  # LLM fills
            category_id=cat1,
            created_at=edge_base + timedelta(days=1),
            updated_at=edge_base + timedelta(days=1),
        ))

        # Edge 2: two versions with the EXACT SAME created_at. The tie-breaker
        # (larger id = newer) must pick the second row (stars=2).
        tie_time = edge_base + timedelta(days=5)
        db.add(ReviewHistory(
            text="First save of this review.", stars=9,
            review_id="rev-tie", tone="satisfied", sentiment="positive",
            category_id=cat1, created_at=tie_time, updated_at=tie_time,
        ))
        db.add(ReviewHistory(
            text="Edited at the same second — this one should win.", stars=2,
            review_id="rev-tie", tone=None, sentiment=None,
            category_id=cat1, created_at=tie_time, updated_at=tie_time,
        ))

        # Edge 3: boundary stars + null text + null mood (pure heuristic path).
        db.add(ReviewHistory(
            text=None, stars=1, review_id="rev-min",
            tone=None, sentiment=None, category_id=cat1,
            created_at=edge_base + timedelta(days=10),
            updated_at=edge_base + timedelta(days=10),
        ))
        db.add(ReviewHistory(
            text=None, stars=10, review_id="rev-max",
            tone=None, sentiment=None, category_id=cat1,
            created_at=edge_base + timedelta(days=11),
            updated_at=edge_base + timedelta(days=11),
        ))

        # Edge 4: unicode / emoji text to prove storage + AI handle it.
        db.add(ReviewHistory(
            text="Amazing 4K HDR, café-quality picture! 👌🔥 画質最高",
            stars=9, review_id="rev-unicode", tone=None, sentiment=None,
            category_id=cat1,
            created_at=edge_base + timedelta(days=12),
            updated_at=edge_base + timedelta(days=12),
        ))

        db.commit()

        total = db.query(ReviewHistory).count()
        distinct = db.query(ReviewHistory.review_id).distinct().count()
        print(
            f"Seeded {len(categories)} categories "
            f"({len(populated)} populated, 1 intentionally empty), "
            f"{distinct} distinct reviews, {total} review-history rows."
        )
        print("Edge cases in category 1: rev-flip, rev-tie, rev-min, rev-max, rev-unicode")
    finally:
        db.close()


if __name__ == "__main__":
    run()
