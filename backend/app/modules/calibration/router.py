from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...core.contracts import Event
from ...core.database import get_db
from ...core.dependencies import require_identity
from ...core.errors import NotFoundError, STUB_RESPONSES
from ..auth.models import UserModel
from ..sessions.models import StudySessionModel
from .schemas import Begin, Run, Current, Target, Progress, CalibrationResult
from . import service

router = APIRouter(tags=["calibration"], responses=STUB_RESPONSES)


def _owned(sid: UUID, user: UserModel, db: Session) -> None:
    row = db.get(StudySessionModel, str(sid))
    if row is None or row.owner_id != user.id:
        raise NotFoundError("Không tìm thấy phiên học.")


@router.post("/sessions/{sid}/calibrations", status_code=201)
def begin(sid: UUID, body: Begin, user: UserModel = Depends(require_identity),
          db: Session = Depends(get_db)) -> Run:
    _owned(sid, user, db)
    return service.begin(sid, body)


@router.get("/sessions/{sid}/calibrations/current", status_code=200)
def current(sid: UUID, user: UserModel = Depends(require_identity),
            db: Session = Depends(get_db)) -> Current:
    _owned(sid, user, db)
    return service.current(sid)


@router.post("/sessions/{sid}/calibrations/{cid}/target", status_code=200)
def target(sid: UUID, cid: UUID, body: Target, user: UserModel = Depends(require_identity),
           db: Session = Depends(get_db)) -> Progress:
    _owned(sid, user, db)
    return service.target(sid, cid, body)


@router.post("/sessions/{sid}/calibrations/{cid}/finish", status_code=200)
def finish(sid: UUID, cid: UUID, body: Event, user: UserModel = Depends(require_identity),
           db: Session = Depends(get_db)) -> CalibrationResult:
    _owned(sid, user, db)
    return service.finish(sid, cid, body)


@router.post("/sessions/{sid}/calibrations/{cid}/cancel", status_code=200)
def cancel(sid: UUID, cid: UUID, body: Event, user: UserModel = Depends(require_identity),
           db: Session = Depends(get_db)) -> CalibrationResult:
    _owned(sid, user, db)
    return service.cancel(sid, cid, body)
