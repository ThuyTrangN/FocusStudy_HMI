from uuid import UUID
from ...core.contracts import Page, Command
from .schemas import CreateSession, SessionSnapshot, Status, DocumentCommand
from ...core.errors import unavailable


def create(body: CreateSession) -> SessionSnapshot:
    raise unavailable("sessions.create")


def list_sessions(cursor: str | None, limit: int, status: Status | None) -> Page[SessionSnapshot]:
    raise unavailable("sessions.list_sessions")


def snapshot(sid: UUID) -> SessionSnapshot:
    raise unavailable("sessions.snapshot")


def start_session(sid: UUID, body: Command) -> SessionSnapshot:
    raise unavailable("sessions.start_session")


def pause_session(sid: UUID, body: Command) -> SessionSnapshot:
    raise unavailable("sessions.pause_session")


def break_session(sid: UUID, body: Command) -> SessionSnapshot:
    raise unavailable("sessions.break_session")


def resume_session(sid: UUID, body: Command) -> SessionSnapshot:
    raise unavailable("sessions.resume_session")


def finish_session(sid: UUID, body: Command) -> SessionSnapshot:
    raise unavailable("sessions.finish_session")


def cancel_session(sid: UUID, body: Command) -> SessionSnapshot:
    raise unavailable("sessions.cancel_session")


def delete_session(sid: UUID) -> None:
    raise unavailable("sessions.delete_session")


def delete_study_data() -> None:
    raise unavailable("sessions.delete_study_data")


def attach_document(sid: UUID, body: DocumentCommand) -> SessionSnapshot:
    raise unavailable("sessions.attach_document")
