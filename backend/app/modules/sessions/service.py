"""FocusStudy Sessions Service.

Implements study session creation, listing, snapshots, lifecycle transitions,
concurrency state versioning, command idempotency, timer intervals,
multi-document linking (session_documents), and library-delete hooks.
"""

from datetime import datetime, timezone
import json
from uuid import UUID, uuid4

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import SessionDocumentModel, SessionIntervalModel, StudySessionModel
from .repository import Repository
from .schemas import (
    Capabilities,
    CreateSession,
    DocumentCommand,
    SessionDocumentItem,
    SessionDocumentList,
    SessionSnapshot,
    Status,
    SupportState,
)
from .session_rules import (
    compute_durations,
    compute_payload_hash,
    validate_transition,
    validate_version,
)
from ..auth.models import UserModel
from ..support.models import SupportStateModel
from ...core.contracts import Command, Page
from ...core.errors import ConflictError, ForbiddenError, NotFoundError
from ...core.timezones import ensure_utc
from ..documents import service as documents_service


# -- helpers ------------------------------------------------------------------

TERMINAL_STATUSES = ("completed", "cancelled")


def _require_session(repo: Repository, sid: UUID, user: UserModel) -> StudySessionModel:
    """Load a session owned by user or raise 404."""
    session = repo.get_session_by_id(str(sid))
    if not session or session.owner_id != user.id:
        raise NotFoundError(message="Khong tim thay phien hoc.")
    return session


def _require_mutable(session: StudySessionModel) -> None:
    """Raise 409 if session is in a terminal state (completed/cancelled)."""
    if session.status in TERMINAL_STATUSES:
        raise ConflictError(
            code="SESSION_TERMINATED",
            message="Phien hoc da ket thuc; khong the thay doi.",
            details={"status": session.status},
        )


def build_snapshot(
    session: StudySessionModel,
    intervals: list[SessionIntervalModel],
    support_record: SupportStateModel | None,
    now: datetime,
) -> SessionSnapshot:
    """Build a complete SessionSnapshot adhering to contracts and calculating live durations."""
    effective_now = (
        ensure_utc(session.ended_at)
        if session.status in TERMINAL_STATUSES and session.ended_at is not None
        else now
    )
    active_ms, paused_ms, break_ms = compute_durations(intervals, effective_now)

    from ..vision.service import status as vision_status
    readiness = vision_status()
    capabilities = Capabilities(head=readiness.head.ready, gaze=readiness.gaze.ready)

    def to_utc(dt: datetime | None) -> datetime | None:
        return ensure_utc(dt) if dt is not None else None

    support = SupportState(
        enabled=bool(support_record.enabled) if support_record else True,
        capabilities=capabilities,
        cooldown_until=to_utc(support_record.cooldown_until) if support_record else None,
        snooze_until=to_utc(support_record.snooze_until) if support_record else None,
        downward_until=to_utc(support_record.downward_until) if support_record else None,
        outside_until=to_utc(support_record.outside_until) if support_record else None,
    )

    return SessionSnapshot(
        id=UUID(session.id),
        goal=session.goal,
        planned_duration_ms=session.planned_duration_ms,
        activity_mode=session.activity_mode,  # type: ignore
        condition=session.condition,  # type: ignore
        document_id=UUID(session.document_id) if session.document_id else None,
        evaluation_id=UUID(session.evaluation_id) if session.evaluation_id else None,
        status=session.status,  # type: ignore
        state_version=session.state_version,
        active_ms=active_ms,
        paused_ms=paused_ms,
        break_ms=break_ms,
        created_at=ensure_utc(session.created_at),
        started_at=to_utc(session.started_at),
        ended_at=to_utc(session.ended_at),
        server_time=now,
        support=support,
    )


def _fill_snapshot_timestamps(data: dict, session: StudySessionModel) -> dict:
    """Backfill created_at/started_at/ended_at for legacy cached command snapshots."""
    data.setdefault("created_at", ensure_utc(session.created_at).isoformat())
    data.setdefault("started_at", ensure_utc(session.started_at).isoformat() if session.started_at else None)
    data.setdefault("ended_at", ensure_utc(session.ended_at).isoformat() if session.ended_at else None)
    return data


# -- CRUD ---------------------------------------------------------------------

def create(body: CreateSession, user: UserModel, db: Session) -> SessionSnapshot:
    """Create a new study session, ensuring at most one active session per user."""
    repo = Repository(db)
    repo.begin_write()

    if body.evaluation_id:
        from ..evaluation.service import validate_link
        validate_link(db, user.id, body.evaluation_id, body.condition)

    open_session = repo.get_open_session_for_user(user.id)
    if open_session:
        raise ConflictError(
            code="ACTIVE_SESSION_EXISTS",
            message="Nguoi dung dang co mot phien hoc chua ket thuc.",
            details={"active_session_id": open_session.id},
        )

    # Validate document owner if initial document_id is provided
    if body.document_id:
        documents_service.get_owned_document(db, user.id, body.document_id)

    now = datetime.now(timezone.utc)
    session_id = str(uuid4())

    try:
        study_session = repo.create_study_session(
            session_id=session_id,
            owner_id=user.id,
            goal=body.goal,
            planned_duration_ms=body.planned_duration_ms,
            activity_mode=body.activity_mode,
            condition=body.condition,
            document_id=str(body.document_id) if body.document_id else None,
            evaluation_id=str(body.evaluation_id) if body.evaluation_id else None,
        )

        # Also create the junction link when creating with a document
        if body.document_id:
            repo.link_document(session_id, str(body.document_id), now)

        # A/B controls contextual adaptation only; both conditions can receive
        # the same baseline support prompts.
        support_enabled = 1
        support_record = repo.get_or_create_support_state(session_id, enabled=support_enabled)

        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError(
            code="ACTIVE_SESSION_EXISTS",
            message="Nguoi dung dang co mot phien hoc chua ket thuc.",
        ) from None
    db.refresh(study_session)

    return build_snapshot(study_session, [], support_record, now)


def list_sessions(
    cursor: str | None,
    limit: int,
    status: Status | None,
    user: UserModel,
    db: Session,
) -> Page[SessionSnapshot]:
    """List sessions owned by current user with cursor pagination."""
    repo = Repository(db)
    now = datetime.now(timezone.utc)
    sessions, next_cursor = repo.list_sessions_for_user(
        user_id=user.id, cursor=cursor, limit=limit, status=status
    )

    snapshots: list[SessionSnapshot] = []
    for s in sessions:
        intervals = repo.get_intervals(s.id)
        support = repo.get_support_state(s.id)
        snapshots.append(build_snapshot(s, intervals, support, now))

    return Page[SessionSnapshot](items=snapshots, next_cursor=next_cursor)


def snapshot(sid: UUID, user: UserModel, db: Session) -> SessionSnapshot:
    """Retrieve full detail snapshot for a session."""
    repo = Repository(db)
    session = _require_session(repo, sid, user)

    now = datetime.now(timezone.utc)
    intervals = repo.get_intervals(session.id)
    support = repo.get_support_state(session.id)
    return build_snapshot(session, intervals, support, now)


# -- Lifecycle commands -------------------------------------------------------

def execute_lifecycle_command(
    sid: UUID,
    action: str,
    body: Command,
    user: UserModel,
    db: Session,
) -> SessionSnapshot:
    """Execute lifecycle transition command with deduplication and state version check."""
    repo = Repository(db)
    repo.begin_write()
    session = _require_session(repo, sid, user)

    # 1. Command deduplication check
    payload_dict = body.model_dump()
    payload_hash = compute_payload_hash(payload_dict)
    existing_cmd = repo.get_command(session.id, str(body.event_id))

    if existing_cmd:
        if existing_cmd.payload_hash == payload_hash:
            data = _fill_snapshot_timestamps(json.loads(existing_cmd.result_json), session)
            return SessionSnapshot.model_validate(data)
        raise ConflictError(
            code="COMMAND_PAYLOAD_MISMATCH",
            message="event_id da ton tai nhung noi dung payload khac.",
        )

    # 2. Version check (optimistic concurrency control)
    validate_version(body.expected_state_version, session.state_version)

    # 3. State transition rule check
    next_status = validate_transition(session.status, action)

    # 4. Timer interval handling
    now = datetime.now(timezone.utc)
    if action == "start":
        session.started_at = now
        repo.close_open_interval(session.id, now)
        repo.create_interval(session.id, "active", now)
    elif action == "pause":
        repo.close_open_interval(session.id, now)
        repo.create_interval(session.id, "paused", now)
    elif action == "break":
        repo.close_open_interval(session.id, now)
        repo.create_interval(session.id, "break", now)
    elif action == "resume":
        repo.close_open_interval(session.id, now)
        repo.create_interval(session.id, "active", now)
    elif action in ("finish", "cancel"):
        session.ended_at = now
        repo.close_open_interval(session.id, now)

    # 5. Apply state changes
    session.status = next_status
    session.state_version += 1

    # 6. Build updated snapshot
    intervals = repo.get_intervals(session.id)
    support = repo.get_support_state(session.id)
    result_snapshot = build_snapshot(session, intervals, support, now)

    # 7. Record command for idempotent retry
    repo.record_command(
        session_id=session.id,
        event_id=str(body.event_id),
        action=action,
        payload_hash=payload_hash,
        result_json=result_snapshot.model_dump_json(),
        client_at=body.client_at,
    )

    db.commit()
    if action in ("pause", "break", "finish", "cancel"):
        from ..calibration import service as calibration_service
        calibration_service.invalidate_stream(sid)
    return result_snapshot


def start_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
    return execute_lifecycle_command(sid, "start", body, user, db)

def pause_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
    return execute_lifecycle_command(sid, "pause", body, user, db)

def break_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
    return execute_lifecycle_command(sid, "break", body, user, db)

def resume_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
    return execute_lifecycle_command(sid, "resume", body, user, db)

def finish_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
    return execute_lifecycle_command(sid, "finish", body, user, db)

def cancel_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
    return execute_lifecycle_command(sid, "cancel", body, user, db)


# -- Legacy single-document attach (backward-compatible) ----------------------

def attach_document(
    sid: UUID,
    body: DocumentCommand,
    user: UserModel,
    db: Session,
) -> SessionSnapshot:
    """Set or clear the active document_id on a session. Also creates the junction link."""
    repo = Repository(db)
    repo.begin_write()
    session = _require_session(repo, sid, user)
    _require_mutable(session)

    payload_dict = body.model_dump()
    payload_hash = compute_payload_hash(payload_dict)
    existing_cmd = repo.get_command(session.id, str(body.event_id))

    if existing_cmd:
        if existing_cmd.payload_hash == payload_hash:
            data = _fill_snapshot_timestamps(json.loads(existing_cmd.result_json), session)
            return SessionSnapshot.model_validate(data)
        raise ConflictError(
            code="COMMAND_PAYLOAD_MISMATCH",
            message="event_id da ton tai nhung noi dung payload khac.",
        )

    validate_version(body.expected_state_version, session.state_version)

    if body.document_id:
        documents_service.get_owned_document(db, user.id, body.document_id)
        # Ensure junction link exists (idempotent)
        if not repo.get_session_document_link(session.id, str(body.document_id)):
            repo.link_document(session.id, str(body.document_id), datetime.now(timezone.utc))

    session.document_id = str(body.document_id) if body.document_id else None
    session.state_version += 1

    now = datetime.now(timezone.utc)
    intervals = repo.get_intervals(session.id)
    support = repo.get_support_state(session.id)
    result_snapshot = build_snapshot(session, intervals, support, now)

    repo.record_command(
        session_id=session.id,
        event_id=str(body.event_id),
        action="attach_document",
        payload_hash=payload_hash,
        result_json=result_snapshot.model_dump_json(),
        client_at=body.client_at,
    )

    db.commit()
    return result_snapshot


# -- Multi-document session-PDF API ------------------------------------------

def list_session_documents(sid: UUID, user: UserModel, db: Session) -> SessionDocumentList:
    """List all PDFs linked to a session with the active document_id."""
    repo = Repository(db)
    session = _require_session(repo, sid, user)
    links = repo.list_linked_documents(session.id)

    def to_utc(dt: datetime) -> datetime:
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt

    items = [
        SessionDocumentItem(document_id=UUID(lk.document_id), linked_at=to_utc(lk.linked_at))
        for lk in links
    ]
    return SessionDocumentList(
        items=items,
        active_document_id=UUID(session.document_id) if session.document_id else None,
        state_version=session.state_version,
    )


def add_session_document(sid: UUID, did: UUID, user: UserModel, db: Session) -> SessionDocumentList:
    """Link a PDF to a session. No-op if already linked. Session must be mutable."""
    repo = Repository(db)
    repo.begin_write()
    session = _require_session(repo, sid, user)
    _require_mutable(session)

    # Verify document exists and belongs to this user
    documents_service.get_owned_document(db, user.id, did)

    did_str = str(did)
    if not repo.get_session_document_link(session.id, did_str):
        repo.link_document(session.id, did_str, datetime.now(timezone.utc))
        session.state_version += 1
        db.commit()
    else:
        db.rollback()

    return list_session_documents(sid, user, db)


def remove_session_document(sid: UUID, did: UUID, user: UserModel, db: Session) -> SessionDocumentList:
    """Unlink a PDF from a session. If it was the active doc, clear document_id."""
    repo = Repository(db)
    repo.begin_write()
    session = _require_session(repo, sid, user)
    _require_mutable(session)

    did_str = str(did)
    removed = repo.unlink_document(session.id, did_str)
    if removed:
        # If the removed doc was the actively-read document, clear it
        if session.document_id == did_str:
            session.document_id = None
        session.state_version += 1
        db.commit()
    else:
        db.rollback()

    return list_session_documents(sid, user, db)


def select_active_document(sid: UUID, did: UUID, user: UserModel, db: Session) -> SessionDocumentList:
    """Set the actively-read PDF for a session. The PDF must be linked already."""
    repo = Repository(db)
    repo.begin_write()
    session = _require_session(repo, sid, user)
    _require_mutable(session)

    documents_service.get_owned_document(db, user.id, did)
    did_str = str(did)
    if not repo.get_session_document_link(session.id, did_str):
        raise NotFoundError(message="Tai lieu chua duoc lien ket voi phien hoc nay.")

    if session.document_id != did_str:
        session.document_id = did_str
        session.state_version += 1
        db.commit()
    else:
        db.rollback()

    return list_session_documents(sid, user, db)


# -- Library-delete hooks (called by Documents service) -----------------------

def count_sessions_using_document(db: Session, document_id: str | UUID) -> int:
    """Return the number of sessions that reference this document via the junction table."""
    repo = Repository(db)
    return repo.count_sessions_using_document(str(document_id))


def detach_document(db: Session, user_id: str | UUID, document_id: str | UUID) -> None:
    """Remove a document from all sessions belonging to user_id.

    Called by the Documents service *within its own delete transaction*. Must NOT commit.
    - Deletes all session_documents rows for this document.
    - Clears document_id on any session where it was the active doc and bumps state_version.
    """
    repo = Repository(db)
    uid_str = str(user_id)
    did_str = str(document_id)

    # 1. Remove junction links (all sessions, not just this user, since FK will cascade anyway)
    affected_session_ids = repo.unlink_document_from_all_sessions(did_str)

    # 2. Clear document_id on sessions where this was the active document
    stmt = select(StudySessionModel).where(
        StudySessionModel.owner_id == uid_str,
        StudySessionModel.document_id == did_str,
    )
    sessions = list(db.scalars(stmt).all())
    for s in sessions:
        s.document_id = None
        s.state_version += 1
    db.flush()


# -- Cleanup ------------------------------------------------------------------

def delete_session(sid: UUID, user: UserModel, db: Session) -> None:
    """Delete a single session (cascade), preserving documents."""
    repo = Repository(db)
    repo.begin_write()
    session = _require_session(repo, sid, user)

    if session.evaluation_id and session.status == "completed":
        from ..evaluation.models import FinalSurveyRecord
        final = db.get(FinalSurveyRecord, session.evaluation_id)
        if final:
            db.delete(final)
    repo.delete_session(session)
    db.commit()
    from ..calibration import service as calibration_service
    calibration_service.invalidate_stream(sid)


def delete_study_data(user: UserModel, db: Session) -> None:
    """Delete all study sessions and evaluation data for user, keeping account and documents."""
    repo = Repository(db)
    repo.begin_write()
    session_ids = list(
        db.scalars(select(StudySessionModel.id).where(StudySessionModel.owner_id == user.id)).all()
    )
    repo.delete_all_study_data_for_user(user.id)

    has_eval = db.execute(
        text("SELECT 1 FROM sqlite_master WHERE type='table' AND name='evaluations'")
    ).scalar()
    if has_eval:
        db.execute(text("DELETE FROM evaluations WHERE owner_id = :owner_id"), {"owner_id": user.id})
    db.commit()
    from ..calibration import service as calibration_service
    for raw_sid in session_ids:
        calibration_service.invalidate_stream(UUID(raw_sid))
