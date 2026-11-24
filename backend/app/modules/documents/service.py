from datetime import datetime, timezone
from uuid import uuid4
from pathlib import PurePosixPath
import stat
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException
from ...core.contracts import Page
from .schemas import Document
from .models import DocumentRecord
from .repository import Repository


def dto(row):
    return Document(**{key: getattr(row, key) for key in Document.model_fields})


def owned(db, user_id, document_id):
    row = Repository(db).owned(user_id, document_id)
    if row is None:
        raise HTTPException(404, "Không tìm thấy tài liệu.")
    return row


def get_owned_document(db, user_id, document_id) -> Document:
    return dto(owned(db, user_id, document_id))


def upload(db, user_id, file, filename, storage) -> Document:
    key = None
    digest = None
    try:
        key, size, digest, count = storage.stage(file)
        existing = Repository(db).duplicate(user_id, digest)
        if existing:
            result = dto(existing)
            storage.remove(key)
            return result
        key = storage.publish(key)
        name = PurePosixPath((filename or "document.pdf").replace("\\", "/")).name
        name = "".join(c for c in name if ord(c) >= 32)[:255] or "document.pdf"
        row = DocumentRecord(id=str(uuid4()), owner_id=str(user_id), filename=name, storage_key=key, file_size=size, sha256=digest, page_count=count, created_at=datetime.now(timezone.utc).isoformat(timespec="microseconds"))
        Repository(db).add(row)
        result = dto(row)
        db.commit()
        return result
    except IntegrityError:
        db.rollback()
        if key:
            storage.remove(key)
        existing = Repository(db).duplicate(user_id, digest)
        if existing:
            return dto(existing)
        raise HTTPException(409, "Không thể lưu metadata tài liệu.") from None
    except BaseException:
        db.rollback()
        if key:
            storage.remove(key)
        raise


def list_documents(db, user_id, cursor=None, limit=20, query=None):
    try:
        offset = int(cursor) if cursor is not None else 0
        if offset < 0 or not 1 <= limit <= 100:
            raise ValueError()
    except (ValueError, TypeError):
        raise HTTPException(422, "Cursor hoặc limit không hợp lệ.") from None
    rows = Repository(db).list(user_id, offset, limit + 1, query)
    return Page[Document](items=[dto(x) for x in rows[:limit]], next_cursor=str(offset + limit) if len(rows) > limit else None)


def read_file(db, user_id, document_id, storage):
    row = owned(db, user_id, document_id)
    try:
        path = storage.path(row.storage_key)
        info = path.stat()
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Not a regular file")
        return path, row.filename, info
    except (OSError, ValueError):
        raise HTTPException(503, "File tài liệu không có trong kho lưu trữ.") from None


def delete_document(db, user_id, document_id, storage, detach):
    row = owned(db, user_id, document_id)
    key = row.storage_key
    path = storage.path(key)
    trash = storage.path(key + ".deleting")
    moved = False
    try:
        detach(db, user_id, document_id)
        if path.exists():
            path.rename(trash)
            moved = True
        Repository(db).delete(row)
        db.commit()
    except BaseException:
        db.rollback()
        if moved:
            trash.rename(path)
        raise
    if moved:
        try:
            trash.unlink()
        except OSError:
            raise HTTPException(503, "Metadata đã xóa; cần dọn file .deleting trong kho.") from None
