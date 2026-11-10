from uuid import UUID
from fastapi import APIRouter, Depends, Query
from ...core.contracts import Page, Command
from .schemas import CreateSession, SessionSnapshot, Status, DocumentCommand
from . import service
from ...core.dependencies import require_identity
from ...core.errors import STUB_RESPONSES

router = APIRouter(tags=["sessions"], responses=STUB_RESPONSES)


@router.post("/sessions", status_code=201, dependencies=[Depends(require_identity)])
def create(body: CreateSession) -> SessionSnapshot:
    return service.create(body)


@router.get("/sessions", status_code=200, dependencies=[Depends(require_identity)])
def list_sessions(cursor: str | None = None, limit: int = Query(20, ge=1, le=100), status: Status | None = None) -> Page[SessionSnapshot]:
    return service.list_sessions(cursor, limit, status)


@router.get("/sessions/{sid}", status_code=200, dependencies=[Depends(require_identity)])
def snapshot(sid: UUID) -> SessionSnapshot:
    return service.snapshot(sid)


@router.post("/sessions/{sid}/start", status_code=200, dependencies=[Depends(require_identity)])
def start_session(sid: UUID, body: Command) -> SessionSnapshot:
    return service.start_session(sid, body)


@router.post("/sessions/{sid}/pause", status_code=200, dependencies=[Depends(require_identity)])
def pause_session(sid: UUID, body: Command) -> SessionSnapshot:
    return service.pause_session(sid, body)


@router.post("/sessions/{sid}/break", status_code=200, dependencies=[Depends(require_identity)])
def break_session(sid: UUID, body: Command) -> SessionSnapshot:
    return service.break_session(sid, body)


@router.post("/sessions/{sid}/resume", status_code=200, dependencies=[Depends(require_identity)])
def resume_session(sid: UUID, body: Command) -> SessionSnapshot:
    return service.resume_session(sid, body)


@router.post("/sessions/{sid}/finish", status_code=200, dependencies=[Depends(require_identity)])
def finish_session(sid: UUID, body: Command) -> SessionSnapshot:
    return service.finish_session(sid, body)


@router.post("/sessions/{sid}/cancel", status_code=200, dependencies=[Depends(require_identity)])
def cancel_session(sid: UUID, body: Command) -> SessionSnapshot:
    return service.cancel_session(sid, body)


@router.delete("/sessions/{sid}", status_code=204, dependencies=[Depends(require_identity)])
def delete_session(sid: UUID) -> None:
    return service.delete_session(sid)


@router.delete("/users/me/study-data", status_code=204, dependencies=[Depends(require_identity)])
def delete_study_data() -> None:
    return service.delete_study_data()


@router.put("/sessions/{sid}/document", status_code=200, dependencies=[Depends(require_identity)])
def attach_document(sid: UUID, body: DocumentCommand) -> SessionSnapshot:
    return service.attach_document(sid, body)
