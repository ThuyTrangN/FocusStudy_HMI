from fastapi import Request
from ...core.errors import unavailable
from .file_storage import FileStorage


def get_storage(request: Request):
    return FileStorage(request.app.state.settings.docs)


def get_detach():
    # Huy supplies detach_document(db, user_id, document_id), no commit.
    from ..sessions import service
    callback = getattr(service, "detach_document", None)
    if callback is None:
        raise unavailable("sessions.detach_document")
    return callback
