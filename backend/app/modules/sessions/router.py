"""FocusStudy Sessions API Router.

Exposes REST endpoints for session lifecycle, listing, snapshots,
document attachment, multi-document linking, and study data cleanup.
"""

from uuid import UUID
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from . import service
from .schemas import (
    CreateSession,
    BreakCommand,
    ReadingPosition,
    ReadingPositionUpdate,
    DashboardResponse,
    DateField,
    DocumentCommand,
    SessionDocumentList,
    SessionSnapshot,
    NumberedSessionPage,
    SessionSortBy,
    SortOrder,
    Status,
)
from ..auth.models import UserModel
from ...core.config import Settings
from ...core.contracts import Command, Page, UTC
from ...core.database import get_db
from ...core.dependencies import get_settings, require_identity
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
    cursor: str | None = Query(None, max_length=2048),
    limit: int = Query(20, ge=1, le=100),
    page: int | None = Query(None, ge=1),
    as_of: UTC | None = None,
    status: list[Status] | None = Query(None),
    q: str | None = Query(None, max_length=200),
    goal: str | None = Query(None, max_length=200),
    date_from: str | None = Query(None, max_length=64),
    date_to: str | None = Query(None, max_length=64),
    date_field: DateField = "created_at",
    tz: str | None = Query(None, max_length=64),
    sort_by: SessionSortBy = "created_at",
    sort_order: SortOrder = "desc",
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Page[SessionSnapshot] | NumberedSessionPage:
    """List study sessions owned by user with search, filters, sorting, and stable pagination."""
    return service.list_sessions(
        cursor=cursor,
        page=page,
        page_as_of=as_of,
        limit=limit,
        status=status,
        q=q,
        goal=goal,
        date_from=date_from,
        date_to=date_to,
        date_field=date_field,
        tz=tz,
        sort_by=sort_by,
        sort_order=sort_order,
        default_timezone=settings.stats_timezone,
        user=user,
        db=db,
    )


@router.get("/sessions/dashboard", status_code=200)
def dashboard(
    tz: str | None = Query(None, max_length=64),
    days: int = Query(7, ge=1, le=90),
    recent_limit: int = Query(5, ge=1, le=20),
    as_of: UTC | None = None,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DashboardResponse:
    """Return user study dashboard with today/week durations, daily breakdown, counts, recent and resumable sessions."""
    return service.dashboard(
        tz=tz,
        days=days,
        recent_limit=recent_limit,
        as_of=as_of,
        default_timezone=settings.stats_timezone,
        user=user,
        db=db,
    )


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
    body: BreakCommand,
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
