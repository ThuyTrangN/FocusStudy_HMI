"""FocusStudy Shared Database and SQLAlchemy Base.

Provides SQLite engine configuration with foreign key constraints enabled,
a unified declarative Base, and request-scoped database sessions.
"""

from collections.abc import Iterator
from pathlib import Path
from fastapi import Request
from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session


class Base(DeclarativeBase):
    """Shared metadata for all module-owned ORM tables."""

    pass


def open_engine(path: Path):
    """Create a SQLite engine with foreign key enforcement and thread safety."""
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        URL.create("sqlite", database=str(path)),
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record):
        # Enforce foreign key constraints in SQLite on every connection
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


def get_db(request: Request) -> Iterator[Session]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    with Session(request.app.state.engine) as session:
        try:
            yield session
        except Exception:
            session.rollback()
            raise
