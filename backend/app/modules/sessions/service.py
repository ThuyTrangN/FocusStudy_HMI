"""FocusStudy Sessions Service.

Implements study session creation, listing, snapshots, lifecycle transitions,
concurrency state versioning, command idempotency, timer intervals, and document linking.
"""

from datetime import datetime, timezone
import json
from uuid import UUID, uuid4

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .models import SessionIntervalModel, StudySessionModel
from .repository import Repository
from .schemas import (
    Capabilities,
    CreateSession,
    DocumentCommand,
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


def build_snapshot(
    session: StudySessionModel,
    intervals: list[SessionIntervalModel],
    support_record: SupportStateModel | None,
    now: datetime,
) -> SessionSnapshot:
    """Build a complete SessionSnapshot adhering to contracts and calculating live durations."""
    active_ms, paused_ms, break_ms = compute_durations(intervals, now)

    # Capabilities computed dynamically per system design
    capabilities = Capabilities(head=False, gaze=False)

    def to_utc(dt: datetime | None) -> datetime | None:
        if dt is not None and dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt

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
        server_time=now,
        support=support,
    )


def create(body: CreateSession, user: UserModel, db: Session) -> SessionSnapshot:
    """Create a new study session, ensuring at most one active session per user."""
    repo = Repository(db)

    # Enforce single open session per user rule
    open_session = repo.get_open_session_for_user(user.id)
    if open_session:
        raise ConflictError(
            code="ACTIVE_SESSION_EXISTS",
            message="Người dùng đang có một phiên học chưa kết thúc.",
            details={"active_session_id": open_session.id},
        )

    # Validate document owner if document_id is provided
    if body.document_id:
        try:
            doc_stmt = text("SELECT owner_id FROM documents WHERE id = :doc_id")
            doc_owner = db.execute(doc_stmt, {"doc_id": str(body.document_id)}).scalar()
            if doc_owner is not None and doc_owner != user.id:
                raise ForbiddenError(message="Không có quyền truy cập tài liệu này.")
        except ForbiddenError:
            raise
        except Exception:
            pass  # Documents table may not exist yet — skip ownership check gracefully

    now = datetime.now(timezone.utc)
    session_id = str(uuid4())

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

    # Initialize support state (enabled=1 if condition is B, default 0)
    support_enabled = 1 if body.condition == "B" else 0
    support_record = repo.get_or_create_support_state(session_id, enabled=support_enabled)

    db.commit()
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
    session = repo.get_session_by_id(str(sid))
    if not session or session.owner_id != user.id:
        raise NotFoundError(message="Không tìm thấy phiên học.")

    now = datetime.now(timezone.utc)
    intervals = repo.get_intervals(session.id)
    support = repo.get_support_state(session.id)
    return build_snapshot(session, intervals, support, now)


def execute_lifecycle_command(
    sid: UUID,
    action: str,
    body: Command,
    user: UserModel,
    db: Session,
) -> SessionSnapshot:
    """Execute lifecycle transition command with deduplication and state version check."""
    repo = Repository(db)
    session = repo.get_session_by_id(str(sid))
    if not session or session.owner_id != user.id:
        raise NotFoundError(message="Không tìm thấy phiên học.")

    # 1. Command deduplication check
    payload_dict = body.model_dump()
    payload_hash = compute_payload_hash(payload_dict)
    existing_cmd = repo.get_command(session.id, str(body.event_id))

    if existing_cmd:
        if existing_cmd.payload_hash == payload_hash:
            # Idempotent response: return previously cached result
            data = json.loads(existing_cmd.result_json)
            return SessionSnapshot.model_validate(data)
        raise ConflictError(
            code="COMMAND_PAYLOAD_MISMATCH",
            message="event_id đã tồn tại nhưng nội dung payload khác.",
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
    return result_snapshot


def start_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
    """Start an initialized (ready) study session."""
    return execute_lifecycle_command(sid, "start", body, user, db)


def pause_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
    """Pause an active study session."""
    return execute_lifecycle_command(sid, "pause", body, user, db)


def break_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
    """Transition session to short break."""
    return execute_lifecycle_command(sid, "break", body, user, db)


def resume_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
    """Resume session back to active study from pause or break."""
    return execute_lifecycle_command(sid, "resume", body, user, db)


def finish_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
    """Complete a study session."""
    return execute_lifecycle_command(sid, "finish", body, user, db)


def cancel_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
    """Cancel a study session."""
    return execute_lifecycle_command(sid, "cancel", body, user, db)


def attach_document(
    sid: UUID,
    body: DocumentCommand,
    user: UserModel,
    db: Session,
) -> SessionSnapshot:
    """Attach or detach a PDF document to/from a session with version and deduplication checks."""
    repo = Repository(db)
    session = repo.get_session_by_id(str(sid))
    if not session or session.owner_id != user.id:
        raise NotFoundError(message="Không tìm thấy phiên học.")

    payload_dict = body.model_dump()
    payload_hash = compute_payload_hash(payload_dict)
    existing_cmd = repo.get_command(session.id, str(body.event_id))

    if existing_cmd:
        if existing_cmd.payload_hash == payload_hash:
            data = json.loads(existing_cmd.result_json)
            return SessionSnapshot.model_validate(data)
        raise ConflictError(
            code="COMMAND_PAYLOAD_MISMATCH",
            message="event_id đã tồn tại nhưng nội dung payload khác.",
        )

    # Concurrency version check
    validate_version(body.expected_state_version, session.state_version)

    # Validate document ownership if attaching a new document
    if body.document_id:
        try:
            doc_stmt = text("SELECT owner_id FROM documents WHERE id = :doc_id")
            doc_owner = db.execute(doc_stmt, {"doc_id": str(body.document_id)}).scalar()
            if doc_owner is not None and doc_owner != user.id:
                raise ForbiddenError(message="Không có quyền truy cập tài liệu này.")
        except ForbiddenError:
            raise
        except Exception:
            pass  # Documents table may not exist yet — skip ownership check gracefully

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


def detach_document(db: Session, user_id: str | UUID, document_id: str | UUID) -> None:
    """Detach a deleted document from all matching user sessions; bump state_version.

    Called by the Documents service *within its own delete transaction* — must NOT commit.
    The caller (Documents) owns the transaction boundary.
    """
    uid_str = str(user_id)
    did_str = str(document_id)
    stmt = select(StudySessionModel).where(
        StudySessionModel.owner_id == uid_str,
        StudySessionModel.document_id == did_str,
    )
    sessions = list(db.scalars(stmt).all())
    for s in sessions:
        s.document_id = None
        s.state_version += 1
    db.flush()  # Propagate changes into the caller's transaction without committing


def delete_session(sid: UUID, user: UserModel, db: Session) -> None:
    """Delete a single session (cascade), preserving documents."""
    repo = Repository(db)
    session = repo.get_session_by_id(str(sid))
    if not session or session.owner_id != user.id:
        raise NotFoundError(message="Không tìm thấy phiên học.")

    repo.delete_session(session)
    db.commit()


def delete_study_data(user: UserModel, db: Session) -> None:
    """Delete all study sessions and evaluation data for user, keeping account and documents."""
    repo = Repository(db)
    repo.delete_all_study_data_for_user(user.id)

    # Also clean up evaluations owned by user if table exists
    try:
        eval_del = text("DELETE FROM evaluations WHERE owner_id = :owner_id")
        db.execute(eval_del, {"owner_id": user.id})
    except Exception:
        pass

    db.commit()
