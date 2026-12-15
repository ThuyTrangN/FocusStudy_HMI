from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...core.contracts import Event
from ...core.database import get_db
from ...core.dependencies import require_identity
from ...core.errors import ConflictError, NotFoundError, STUB_RESPONSES
from ..auth.models import UserModel
from ..sessions.models import StudySessionModel
from .schemas import Begin, Run, Current, Target, Progress, CalibrationResult
from . import service

router = APIRouter(tags=["calibration"], responses=STUB_RESPONSES)


def _owned(sid: UUID, user: UserModel, db: Session) -> StudySessionModel:
    row = db.get(StudySessionModel, str(sid))
    if row is None or row.owner_id != user.id:
        raise NotFoundError("Không tìm thấy phiên học.")
    return row


def _running(row: StudySessionModel) -> int:
    if row.status != "running":
        raise ConflictError("Bắt đầu hoặc tiếp tục phiên học trước khi hiệu chỉnh.",
                            code="CALIBRATION_SESSION_NOT_RUNNING")
    return row.state_version


@router.post("/sessions/{sid}/calibration-workspace")
def workspace(sid: UUID, body: Begin, user: UserModel = Depends(require_identity),
              db: Session = Depends(get_db)):
    from ..sessions.repository import Repository
    from ..sessions import service as sessions_service
    repo = Repository(db)
    repo.begin_write()
    row = _owned(sid, user, db)
    version = _running(row)
    if version != body.expected_state_version:
        raise ConflictError("Phiên đã thay đổi. Hãy cập nhật trước khi hiệu chỉnh.", code="STATE_VERSION_MISMATCH")
    from ..sessions.auto_finish import finish_due
    if finish_due(db, row):
        db.commit()
        return sessions_service.snapshot(sid, user, db)
    if not row.calibration_hold:
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)
        current = repo.get_open_interval(str(sid))
        if current and current.kind == 'active':
            repo.close_open_interval(str(sid), now)
            repo.create_interval(str(sid), 'paused', now)
        row.calibration_hold = 1
        db.commit()
    else:
        db.commit()
    return sessions_service.snapshot(sid, user, db)


@router.post("/sessions/{sid}/calibrations", status_code=201)
def begin(sid: UUID, body: Begin, user: UserModel = Depends(require_identity),
          db: Session = Depends(get_db)) -> Run:
    version = _running(_owned(sid, user, db))
    if body.expected_state_version != version:
        raise ConflictError("Trạng thái phiên đã thay đổi. Hãy tải lại trước khi hiệu chỉnh.",
                            code="STATE_VERSION_MISMATCH")
    return service.begin(sid, body, db)


@router.get("/sessions/{sid}/calibrations/current", status_code=200)
def current(sid: UUID, user: UserModel = Depends(require_identity),
            db: Session = Depends(get_db)) -> Current:
    _owned(sid, user, db)
    return service.current(sid, db)


@router.post("/sessions/{sid}/calibrations/{cid}/target", status_code=200)
def target(sid: UUID, cid: UUID, body: Target, user: UserModel = Depends(require_identity),
           db: Session = Depends(get_db)) -> Progress:
    version = _running(_owned(sid, user, db))
    return service.target(sid, cid, body, version)


@router.post("/sessions/{sid}/calibrations/{cid}/finish", status_code=200)
def finish(sid: UUID, cid: UUID, body: Event, user: UserModel = Depends(require_identity),
           db: Session = Depends(get_db)) -> CalibrationResult:
    version = _running(_owned(sid, user, db))
    return service.finish(sid, cid, db, version)


@router.post("/sessions/{sid}/calibrations/{cid}/cancel", status_code=200)
def cancel(sid: UUID, cid: UUID, body: Event, user: UserModel = Depends(require_identity),
           db: Session = Depends(get_db)) -> CalibrationResult:
    _owned(sid, user, db)
    return service.cancel(sid, cid, db)
