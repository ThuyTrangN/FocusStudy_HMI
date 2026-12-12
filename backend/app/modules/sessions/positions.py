"""Reading position repository; SQLite writes serialize validation and upsert."""

from sqlalchemy.dialects.sqlite import insert
from .models import ReadingPositionModel


def begin_write(db):
    connection = db.connection()
    if not connection.connection.driver_connection.in_transaction:
        connection.exec_driver_sql("BEGIN IMMEDIATE")


def get(db, sid, did):
    return db.get(ReadingPositionModel, (sid, did))


def upsert(db, sid, did, page_number, zoom, now):
    statement = insert(ReadingPositionModel).values(
        session_id=sid, document_id=did, page_number=page_number,
        zoom=zoom, updated_at=now,
    )
    db.execute(statement.on_conflict_do_update(
        index_elements=["session_id", "document_id"],
        set_={"page_number": page_number, "zoom": zoom, "updated_at": now},
        # Identical retries preserve the original updated_at.
        where=(ReadingPositionModel.page_number != page_number)
              | (ReadingPositionModel.zoom != zoom),
    ))
    db.flush()
    db.expire_all()
    return get(db, sid, did)
