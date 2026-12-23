"""Celery tasks. The access-log write is fully async — the API never awaits it."""

import logging

from app.celery_app import celery_app
from app.database import SessionLocal
from app.models import AccessLog

logger = logging.getLogger(__name__)


@celery_app.task(name="app.tasks.log_access")
def log_access(text: str) -> int:
    """Insert an AccessLog row. Runs in a worker with its own DB session."""
    db = SessionLocal()
    try:
        entry = AccessLog(text=text)
        db.add(entry)
        db.commit()
        db.refresh(entry)
        return entry.id
    except Exception:
        db.rollback()
        logger.exception("Failed to write access log: %s", text)
        raise
    finally:
        db.close()
