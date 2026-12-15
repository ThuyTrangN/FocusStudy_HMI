"""Authenticated Support API; all mutations share the request DB transaction."""
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...core.contracts import Command, Page
from ...core.database import get_db
from ...core.dependencies import require_identity
from ...core.errors import ConflictError, NotFoundError, STUB_RESPONSES
from ..auth.models import UserModel
from ..sessions import service as sessions_service
from ..sessions.models import StudySessionModel
from ..sessions.schemas import SessionSnapshot, SupportState
from .models import PromptRow
from .schemas import Toggle, Prompt, Shown, Feedback, FeedbackResult, Rating
from .service import PromptExpired, SupportService
from .repository import Repository
from .report_sources import get_support_sources
from ..reports.sources import get_sources


@asynccontextmanager
async def _report_provider(app):
    """Use the Reports extension point, preserving any provider supplied by the host."""
    overrides = app.dependency_overrides
    registered = get_sources not in overrides
    if registered:
        overrides[get_sources] = get_support_sources
    try:
        yield
    finally:
        if registered and overrides.get(get_sources) is get_support_sources:
            overrides.pop(get_sources)


router = APIRouter(tags=["support"], responses=STUB_RESPONSES, lifespan=_report_provider)


def _owned(sid: UUID, user: UserModel, db: Session) -> StudySessionModel:
    row = db.get(StudySessionModel, str(sid))
    if row is None or row.owner_id != user.id:
        raise NotFoundError("Không tìm thấy phiên học.")
    return row


def _require_mutable(session: StudySessionModel) -> None:
    if session.status in ("completed", "cancelled"):
        raise ConflictError(
            "Phiên học đã kết thúc; không thể thao tác hỗ trợ.",
            code="SESSION_TERMINATED",
        )


def _prompt(row: PromptRow) -> Prompt:
    return Prompt.model_validate({
        "id": row.id, "status": row.status, "reason": row.reason,
        "kind": row.kind, "message_key": row.message_key,
        "choices": row.choices_json, "eligible_at": row.eligible_at,
        "sent_at": row.sent_at, "shown_at": row.shown_at,
        "expires_at": row.expires_at,
    })


@router.put("/sessions/{sid}/support", status_code=200)
def toggle(sid: UUID, body: Toggle, user: UserModel = Depends(require_identity),
           db: Session = Depends(get_db)) -> SessionSnapshot:
    repo = Repository(db)
    repo.lock()
    study = _owned(sid, user, db)
    if repo.reserve(sid, body.event_id, action="toggle", enabled=body.enabled,
                    version=body.expected_state_version):
        _require_mutable(study)
        if study.state_version != body.expected_state_version:
            raise ConflictError("Trạng thái phiên đã thay đổi.", code="STATE_VERSION_MISMATCH")
        SupportService(db).toggle(sid, body.enabled)
    db.commit()
    return sessions_service.snapshot(sid, user, db)


@router.get("/sessions/{sid}/support", status_code=200)
def state(sid: UUID, user: UserModel = Depends(require_identity),
          db: Session = Depends(get_db)) -> SupportState:
    _owned(sid, user, db)
    return sessions_service.snapshot(sid, user, db).support


@router.get("/sessions/{sid}/prompts", status_code=200)
def prompts(sid: UUID, cursor: str | None = None,
            limit: int = Query(20, ge=1, le=100),
            user: UserModel = Depends(require_identity),
            db: Session = Depends(get_db)) -> Page[Prompt]:
    _owned(sid, user, db)
    rows = SupportService(db).prompts(sid, limit=limit)
    db.commit()  # persist TTL transitions performed by expire_due()
    return Page[Prompt](items=[_prompt(row) for row in rows], next_cursor=None)


@router.post("/sessions/{sid}/prompts/{pid}/shown", status_code=200)
def shown(sid: UUID, pid: UUID, body: Shown,
          user: UserModel = Depends(require_identity),
          db: Session = Depends(get_db)) -> Prompt:
    repo = Repository(db)
    repo.lock()
    session = _owned(sid, user, db)
    _require_mutable(session)
    try:
        repo.reserve(sid, body.event_id, action="shown", pid=str(pid))
        row = SupportService(db).acknowledge_shown(sid, pid, body.client_at)
    except LookupError as exc:
        raise NotFoundError("Không tìm thấy thông báo.") from exc
    db.commit()
    return _prompt(row)


@router.post("/sessions/{sid}/prompts/{pid}/feedback", status_code=201)
def feedback(sid: UUID, pid: UUID, body: Feedback,
             user: UserModel = Depends(require_identity),
             db: Session = Depends(get_db)) -> FeedbackResult:
    Repository(db).lock()
    session = _owned(sid, user, db)
    _require_mutable(session)
    try:
        row, duplicate = SupportService(db).feedback(
            sid, pid, body.choice, body.event_id, condition=session.condition)
    except LookupError as exc:
        raise NotFoundError("Không tìm thấy thông báo.") from exc
    except ValueError as exc:
        if isinstance(exc, PromptExpired):
            db.commit()
        raise ConflictError(str(exc), code="PROMPT_NOT_ACTIONABLE") from exc

    if body.choice == "take_break" and not duplicate:
        snapshot = sessions_service.break_session(
            sid, Command(event_id=body.event_id,
                         expected_state_version=session.state_version,
                         client_at=datetime.now(timezone.utc)), user, db)
    else:
        snapshot = sessions_service.snapshot(sid, user, db)
    db.commit()
    return FeedbackResult(choice=row.choice, effects=row.effects_json,
                          snapshot=snapshot, support_state=snapshot.support,
                          duplicate=duplicate)


@router.put("/sessions/{sid}/prompts/{pid}/rating", status_code=200)
def rate(sid: UUID, pid: UUID, body: Rating,
         user: UserModel = Depends(require_identity),
         db: Session = Depends(get_db)) -> Rating:
    _owned(sid, user, db)
    try:
        row = SupportService(db).rate(sid, pid, body.helpful)
    except LookupError as exc:
        raise NotFoundError("Không tìm thấy thông báo.") from exc
    except ValueError as exc:
        raise ConflictError(str(exc), code="PROMPT_NOT_RATEABLE") from exc
    db.commit()
    return Rating(helpful=row.helpful)


@router.post("/sessions/{sid}/away-reminders", status_code=201)
def away_reminder(sid: UUID, body: Shown, user: UserModel = Depends(require_identity),
                  db: Session = Depends(get_db)) -> Prompt:
    """A displayed, client-reported reminder; never a camera observation."""
    from datetime import timedelta
    from sqlalchemy import select
    from .service import utcnow, dt
    Repository(db).lock()
    study = _owned(sid, user, db)
    old = db.get(PromptRow, str(body.event_id))
    if old is not None:
        if old.session_id != str(sid) or old.reason != "tab_away":
            raise ConflictError("Mã lời nhắc đã được dùng.")
        return _prompt(old)
    _require_mutable(study)
    if study.status != "running" or study.calibration_hold:
        raise ConflictError("Phiên học hiện không chạy.")
    service = SupportService(db)
    now = utcnow()
    previous = db.scalar(select(PromptRow).where(PromptRow.session_id == str(sid),
        PromptRow.reason == "tab_away").order_by(PromptRow.eligible_at.desc()).limit(1))
    if previous and now - dt(previous.eligible_at) < timedelta(minutes=3):
        raise ConflictError("Lời nhắc rời tab đang trong thời gian giãn cách.")
    row = service.create_prompt(sid, reason="tab_away", message_key="tab_away",
        kind="page_visibility", choices=["return_to_study"], now=now)
    if row is None:
        db.commit()
        raise ConflictError("Chưa đủ điều kiện lưu lời nhắc.")
    row.id = str(body.event_id)
    db.flush()
    service.acknowledge_shown(sid, body.event_id, body.client_at, now=now)
    db.commit()
    return _prompt(row)
