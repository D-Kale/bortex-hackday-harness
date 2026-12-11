from __future__ import annotations

import logging
from collections.abc import Generator
from typing import Any

from sqlalchemy import Engine, event, text
from sqlmodel import Session, create_engine

logger = logging.getLogger(__name__)


def build_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy/SQLModel engine with SQLite WAL & FK enforcement."""
    is_sqlite = database_url.startswith("sqlite")
    connect_args: dict[str, Any] = {}
    if is_sqlite:
        connect_args = {"check_same_thread": False, "timeout": 15.0}

    engine = create_engine(
        database_url,
        echo=False,
        connect_args=connect_args,
    )

    if is_sqlite:

        @event.listens_for(engine, "connect")
        def _configure_sqlite_connection(dbapi_connection: Any, _: Any) -> None:
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA foreign_keys=ON;")
                try:
                    cursor.execute("PRAGMA journal_mode=WAL;")
                    cursor.execute("PRAGMA synchronous=NORMAL;")
                except Exception as exc:  # pragma: no cover - filesystem fallback
                    logger.warning(
                        "SQLite WAL mode could not be enabled (falling back to default journal mode): %s",
                        exc,
                    )
            finally:
                cursor.close()

    return engine


def check_db_health(engine: Engine) -> tuple[bool, str]:
    """Verify database connectivity and report active SQLite journal mode."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            journal_mode = "non_sqlite"
            if engine.dialect.name == "sqlite":
                row = conn.execute(text("PRAGMA journal_mode;")).fetchone()
                journal_mode = str(row[0]).lower() if row else "unknown"
            return True, journal_mode
    except Exception as exc:
        logger.exception("Database health check failed: %s", exc)
        return False, "error"


def session_generator(engine: Engine) -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session
