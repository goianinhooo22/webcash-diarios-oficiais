"""Camada de banco de dados."""

import logging

from sqlalchemy.exc import SQLAlchemyError

from app.database.models import Base
from app.database.session import SessionLocal, engine

logger = logging.getLogger(__name__)


def init_db() -> None:
    try:
        Base.metadata.create_all(bind=engine)
    except SQLAlchemyError as exc:
        logger.warning("Database initialization skipped: %s", exc)
        return
