"""Tests for the core query logic — the rules that are easy to get wrong.

Each test arranges a few rows, calls a crud function, and asserts the outcome.
"""

from datetime import datetime

import pytest

from app import crud
from tests.conftest import make_category, make_review


def test_latest_version_wins(db_session):
    """Only the newest version of a review_id should be used."""
    make_category(db_session, 1, "A")
    make_review(db_session, 1, "rev-1", 10, 1, datetime(2026, 1, 1))  # old
    make_review(db_session, 2, "rev-1", 1, 1, datetime(2026, 1, 2))   # newer

    rows, _ = crud.get_reviews_by_category(db_session, 1)

    assert len(rows) == 1            # two versions collapse to one review
    assert rows[0].stars == 1        # the NEWER edit, not the old 10


def test_tie_breaker_same_created_at(db_session):
    """When two versions share created_at, the larger id (newer) wins."""
    make_category(db_session, 1, "A")
    same_time = datetime(2026, 1, 1, 12, 0, 0)
    make_review(db_session, 1, "rev-1", 9, 1, same_time)
    make_review(db_session, 2, "rev-1", 2, 1, same_time)  # same second, higher id

    rows, _ = crud.get_reviews_by_category(db_session, 1)

    assert len(rows) == 1
    assert rows[0].stars == 2        # id=2 is treated as the newer version


def test_latest_version_category_move(db_session):
    """If an edit moves a review to another category, it must leave the old one."""
    make_category(db_session, 1, "A")
    make_category(db_session, 2, "B")
    make_review(db_session, 1, "rev-1", 5, 1, datetime(2026, 1, 1))  # started in cat 1
    make_review(db_session, 2, "rev-1", 5, 2, datetime(2026, 1, 2))  # moved to cat 2

    in_cat1, _ = crud.get_reviews_by_category(db_session, 1)
    in_cat2, _ = crud.get_reviews_by_category(db_session, 2)

    assert in_cat1 == []             # gone from old category
    assert len(in_cat2) == 1         # present in new category


def test_trends_orders_by_avg_desc_top5_and_excludes_empty(db_session):
    """Top 5 by average stars, highest first; empty categories don't appear."""
    for i in range(1, 8):
        make_category(db_session, i, f"C{i}")
    # cat i gets one review with stars = (11 - i): cat1=10, cat2=9, ... cat6=5
    for i in range(1, 7):
        make_review(db_session, i, f"rev-{i}", 11 - i, i, datetime(2026, 1, i))
    # cat7 intentionally has NO reviews

    trends = crud.get_trends(db_session, limit=5)

    names = [t["name"] for t in trends]
    assert names == ["C1", "C2", "C3", "C4", "C5"]      # sorted by avg desc, top 5
    assert "C6" not in names                             # dropped by the limit
    assert "C7" not in names                             # empty -> excluded
    assert trends[0]["average_stars"] == 10.0


def test_total_reviews_counts_distinct_not_history_rows(db_session):
    """total_reviews counts unique reviews (latest versions), not every edit."""
    make_category(db_session, 1, "A")
    make_review(db_session, 1, "rev-1", 5, 1, datetime(2026, 1, 1))  # v1
    make_review(db_session, 2, "rev-1", 7, 1, datetime(2026, 1, 2))  # v2 (latest)
    make_review(db_session, 3, "rev-2", 8, 1, datetime(2026, 1, 3))  # another review

    trends = crud.get_trends(db_session, limit=5)
    cat = next(t for t in trends if t["id"] == 1)

    assert cat["total_reviews"] == 2           # two distinct reviews, not 3 rows
    assert cat["average_stars"] == 7.5         # avg of latest: (7 + 8) / 2


def test_pagination_page_size_and_cursor(db_session):
    """15 per page, keyset cursor, newest first, null cursor on last page."""
    make_category(db_session, 1, "A")
    for i in range(1, 21):  # 20 distinct reviews
        make_review(db_session, i, f"rev-{i:02d}", 5, 1, datetime(2026, 1, i))

    page1, cursor1 = crud.get_reviews_by_category(db_session, 1)
    assert len(page1) == 15
    assert cursor1 is not None
    assert page1[0].created_at > page1[-1].created_at   # newest first

    page2, cursor2 = crud.get_reviews_by_category(db_session, 1, cursor=cursor1)
    assert len(page2) == 5
    assert cursor2 is None                              # last page

    ids1 = {r.id for r in page1}
    ids2 = {r.id for r in page2}
    assert ids1.isdisjoint(ids2)                        # no overlap between pages


def test_cursor_roundtrip_and_invalid():
    """A cursor encodes/decodes losslessly; garbage raises ValueError."""
    when = datetime(2026, 1, 2, 15, 30, 0)
    cursor = crud.encode_cursor(when, 42)
    decoded_when, decoded_id = crud.decode_cursor(cursor)
    assert decoded_when == when
    assert decoded_id == 42

    with pytest.raises(ValueError):
        crud.decode_cursor("!!!not-a-valid-cursor!!!")


def test_stars_check_constraint(db_session):
    """The DB itself must reject stars outside 1..10."""
    from sqlalchemy.exc import IntegrityError

    make_category(db_session, 1, "A")
    bad = crud.ReviewHistory(
        id=1, review_id="rev-1", stars=11, text="x", category_id=1,
        created_at=datetime(2026, 1, 1), updated_at=datetime(2026, 1, 1),
    )
    db_session.add(bad)
    with pytest.raises(IntegrityError):
        db_session.commit()
