"""FocusStudy Sessions API Router.

Exposes REST endpoints for session lifecycle, listing, snapshots,
document attachment, multi-document linking, and study data cleanup.
"""

from uuid import UUID
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from . import service
from .schemas import (CreateSession, DocumentCommand, SessionDocumentList, SessionSnapshot, Status,
                      ReadingPosition, ReadingPositionUpdate)
from ..auth.models import UserModel
from ...core.contracts import Command, Page
from ...core.database import get_db
from ...core.dependencies import require_identity
from ...core.errors import STUB_RESPONSES

router = APIRouter(tags=["sessions"], responses=STUB_RESPONSES)


@router.post("/sessions", status_code=201)
def create(
    body: CreateSession,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> SessionSnapshot:
    """Create a new study session."""
    return service.create(body, user=user, db=db)


@router.get("/sessions", status_code=200)
def list_sessions(
    cursor: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    status: Status | None = None,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> Page[SessionSnapshot]:
    """List study sessions owned by user."""
    return service.list_sessions(cursor=cursor, limit=limit, status=status, user=user, db=db)


@router.get("/sessions/{sid}", status_code=200)
def snapshot(
    sid: UUID,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> SessionSnapshot:
    """Get full session snapshot."""
    return service.snapshot(sid=sid, user=user, db=db)


@router.post("/sessions/{sid}/start", status_code=200)
def start_session(
    sid: UUID,
    body: Command,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> SessionSnapshot:
    return service.start_session(sid=sid, body=body, user=user, db=db)


@router.post("/sessions/{sid}/pause", status_code=200)
def pause_session(
    sid: UUID,
    body: Command,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> SessionSnapshot:
    return service.pause_session(sid=sid, body=body, user=user, db=db)


@router.post("/sessions/{sid}/break", status_code=200)
def break_session(
    sid: UUID,
    body: Command,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> SessionSnapshot:
    return service.break_session(sid=sid, body=body, user=user, db=db)


@router.post("/sessions/{sid}/resume", status_code=200)
def resume_session(
    sid: UUID,
    body: Command,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> SessionSnapshot:
    return service.resume_session(sid=sid, body=body, user=user, db=db)


@router.post("/sessions/{sid}/finish", status_code=200)
def finish_session(
    sid: UUID,
    body: Command,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> SessionSnapshot:
    return service.finish_session(sid=sid, body=body, user=user, db=db)


@router.post("/sessions/{sid}/cancel", status_code=200)
def cancel_session(
    sid: UUID,
    body: Command,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> SessionSnapshot:
    return service.cancel_session(sid=sid, body=body, user=user, db=db)


@router.delete("/sessions/{sid}", status_code=204)
def delete_session(
    sid: UUID,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> None:
    return service.delete_session(sid=sid, user=user, db=db)


@router.delete("/users/me/study-data", status_code=204)
def delete_study_data(
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> None:
    return service.delete_study_data(user=user, db=db)


# -- Legacy single-document endpoint (backward compatible) --------------------

@router.put("/sessions/{sid}/document", status_code=200)
def attach_document(
    sid: UUID,
    body: DocumentCommand,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> SessionSnapshot:
    """Set or clear the active PDF for a session (legacy, still supported)."""
    return service.attach_document(sid=sid, body=body, user=user, db=db)


# -- Multi-document session-PDF endpoints -------------------------------------

@router.get("/sessions/{sid}/documents", status_code=200)
def list_session_documents(
    sid: UUID,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> SessionDocumentList:
    """List all PDFs linked to a session."""
    return service.list_session_documents(sid=sid, user=user, db=db)


@router.put("/sessions/{sid}/documents/{did}", status_code=200)
def add_session_document(
    sid: UUID,
    did: UUID,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> SessionDocumentList:
    """Link a PDF to a session. Idempotent if already linked."""
    return service.add_session_document(sid=sid, did=did, user=user, db=db)


@router.delete("/sessions/{sid}/documents/{did}", status_code=200)
def remove_session_document(
    sid: UUID,
    did: UUID,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> SessionDocumentList:
    """Unlink a PDF from a session."""
    return service.remove_session_document(sid=sid, did=did, user=user, db=db)


@router.put("/sessions/{sid}/active-document/{did}", status_code=200)
def select_active_document(
    sid: UUID,
    did: UUID,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> SessionDocumentList:
    """Set which linked PDF is currently being read."""
    return service.select_active_document(sid=sid, did=did, user=user, db=db)


@router.get("/sessions/{sid}/documents/{did}/position", response_model=ReadingPosition)
def reading_position(
    sid: UUID, did: UUID, response: Response,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> ReadingPosition:
    response.headers["Cache-Control"] = "private, no-store"
    return service.get_reading_position(sid, did, user, db)


@router.put("/sessions/{sid}/documents/{did}/position", response_model=ReadingPosition)
def save_reading_position(
    sid: UUID, did: UUID, body: ReadingPositionUpdate, response: Response,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> ReadingPosition:
    response.headers["Cache-Control"] = "private, no-store"
    return service.save_reading_position(sid, did, body, user, db)
