from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session
from fastapi import Request
from collections.abc import Iterator

class Base(DeclarativeBase):
    """Shared metadata for future module-owned ORM tables."""

def open_engine(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(URL.create("sqlite", database=str(path)), connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, record):
        connection.execute("PRAGMA foreign_keys=ON")

    return engine

def get_db(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session
