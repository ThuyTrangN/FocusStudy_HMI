from datetime import datetime, timezone
from uuid import uuid4
from pathlib import PurePosixPath
import stat
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException
from ...core.contracts import Page
from ...core.errors import AppError
from .file_storage import move_no_replace
from .schemas import Document,NumberedDocumentPage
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


def list_documents(db, user_id, cursor=None, limit=20, query=None, page=None):
    try:
        offset = int(cursor) if cursor is not None else 0
        if offset < 0 or not 1 <= limit <= 100:
            raise ValueError()
    except (ValueError, TypeError):
        raise HTTPException(422, "Cursor hoặc limit không hợp lệ.") from None
    if page is not None:
        if cursor is not None or type(page) is not int or page<1:
            raise HTTPException(422,"Không thể kết hợp page và cursor.")
        connection=db.connection()
        if not connection.connection.driver_connection.in_transaction:connection.exec_driver_sql('BEGIN')
        total=Repository(db).count(user_id,query);pages=(total+limit-1)//limit
        current=min(page,max(1,pages));offset=(current-1)*limit
        rows=Repository(db).list(user_id,offset,limit,query)
        return NumberedDocumentPage(items=[dto(x) for x in rows],next_cursor=str(offset+limit) if current<pages else None,page=current,total_items=total,total_pages=pages)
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
    try:
        path = storage.path(row.storage_key)
        trash = storage.path(row.storage_key + ".deleting")
        if trash.exists() or (path.exists() and not path.is_file()):
            raise ValueError("Recovery required")
    except (ValueError, OSError):
        raise AppError("DOCUMENT_RECOVERY_REQUIRED",
                       "Kho tài liệu cần được đối soát trước khi xóa.", 409) from None
    moved = False
    try:
        detach(db, user_id, document_id)
        if path.exists():
            try:
                move_no_replace(path, trash)
                moved = True
            except OSError:
                raise AppError("DOCUMENT_FILE_BUSY",
                    "File đang được sử dụng hoặc chưa thể đổi tên. Chưa xóa tài liệu; hãy thử lại.", 409) from None
        Repository(db).delete(row)
        db.commit()
    except BaseException:
        db.rollback()
        # A connection failure can make the outcome of commit uncertain. Re-read
        # metadata before restoring a file; never resurrect a committed deletion.
        try:
            remains = Repository(db).owned(user_id, document_id) is not None
        except Exception:
            raise AppError("DOCUMENT_DELETE_OUTCOME_UNKNOWN",
                "Chưa xác minh được kết quả xóa. Hãy tải lại thư viện; quản trị viên cần đối soát kho.",
                503, {"recovery_required": True}) from None
        if not remains:
            raise AppError("DOCUMENT_CLEANUP_PENDING",
                "Đã xóa tài liệu khỏi thư viện và các phiên. File còn chờ quản trị viên đối soát.",
                503, {"deletion_committed": True, "cleanup_pending": moved}) from None
        if moved:
            try:
                move_no_replace(trash, path)
            except OSError:
                raise AppError("DOCUMENT_RECOVERY_REQUIRED",
                    "Xóa chưa hoàn tất. Metadata được giữ; file cần phục hồi trong thời gian bảo trì.",
                    503, {"deletion_committed": False, "recovery_required": True}) from None
        raise
    if moved:
        try:
            trash.unlink()
        except OSError:
            raise AppError("DOCUMENT_CLEANUP_PENDING",
                "Đã xóa tài liệu khỏi thư viện và các phiên. File còn chờ quản trị viên dọn kho.",
                503, {"deletion_committed": True, "cleanup_pending": True}) from None
