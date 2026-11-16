"""FocusStudy Sessions API Router.

Exposes REST endpoints for session lifecycle, listing, snapshots,
document attachment, and study data cleanup.
"""

from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from . import service
from .schemas import CreateSession, DocumentCommand, SessionSnapshot, Status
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
    """Start an initialized study session."""
    return service.start_session(sid=sid, body=body, user=user, db=db)


@router.post("/sessions/{sid}/pause", status_code=200)
def pause_session(
    sid: UUID,
    body: Command,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> SessionSnapshot:
    """Pause an active study session."""
    return service.pause_session(sid=sid, body=body, user=user, db=db)


@router.post("/sessions/{sid}/break", status_code=200)
def break_session(
    sid: UUID,
    body: Command,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> SessionSnapshot:
    """Take a short break from the session."""
    return service.break_session(sid=sid, body=body, user=user, db=db)


@router.post("/sessions/{sid}/resume", status_code=200)
def resume_session(
    sid: UUID,
    body: Command,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> SessionSnapshot:
    """Resume session after pause or break."""
    return service.resume_session(sid=sid, body=body, user=user, db=db)


@router.post("/sessions/{sid}/finish", status_code=200)
def finish_session(
    sid: UUID,
    body: Command,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> SessionSnapshot:
    """Complete a study session."""
    return service.finish_session(sid=sid, body=body, user=user, db=db)


@router.post("/sessions/{sid}/cancel", status_code=200)
def cancel_session(
    sid: UUID,
    body: Command,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> SessionSnapshot:
    """Cancel a study session."""
    return service.cancel_session(sid=sid, body=body, user=user, db=db)


@router.delete("/sessions/{sid}", status_code=204)
def delete_session(
    sid: UUID,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> None:
    """Delete a study session and associated intervals/commands."""
    return service.delete_session(sid=sid, user=user, db=db)


@router.delete("/users/me/study-data", status_code=204)
def delete_study_data(
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> None:
    """Delete all study data for current user, preserving account and documents."""
    return service.delete_study_data(user=user, db=db)


@router.put("/sessions/{sid}/document", status_code=200)
def attach_document(
    sid: UUID,
    body: DocumentCommand,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> SessionSnapshot:
    """Attach or detach a PDF document from a session."""
    return service.attach_document(sid=sid, body=body, user=user, db=db)
