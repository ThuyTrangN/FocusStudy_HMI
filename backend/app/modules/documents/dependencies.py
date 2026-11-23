from fastapi import Request
from ...core.errors import unavailable
from .file_storage import FileStorage


def get_storage(request: Request):
    return FileStorage(request.app.state.settings.docs)


def get_detach():
    """Return sessions.service.detach_document callback. Huy supplies this."""
    from ..sessions import service
    callback = getattr(service, "detach_document", None)
    if callback is None:
        raise unavailable("sessions.detach_document")
    return callback


def get_count_sessions():
    """Return sessions.service.count_sessions_using_document callback."""
    from ..sessions import service
    callback = getattr(service, "count_sessions_using_document", None)
    if callback is None:
        raise unavailable("sessions.count_sessions_using_document")
    return callback
