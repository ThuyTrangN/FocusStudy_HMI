"""Persist calibration as its own timer interval, never as active study time."""
from datetime import datetime,timedelta,timezone
from uuid import uuid4
from ..sessions.models import StudySessionModel,SessionIntervalModel
from ..sessions.repository import Repository
from ...core.errors import ConflictError
from ...core.timezones import ensure_utc

def begin(db,sid,cid,version):
    repo=Repository(db);repo.begin_write()
    session=db.get(StudySessionModel,str(sid),populate_existing=True)
    if session is None or session.status!='running' or session.state_version!=version:
        raise ConflictError('Phiên đã thay đổi trước khi hiệu chỉnh.',code='CALIBRATION_CONTEXT_CHANGED')
    current=repo.get_open_interval(str(sid))
    if current and current.id==str(cid):return
    if current and current.kind=='calibration':
        raise ConflictError('Đang có lượt hiệu chỉnh khác. Hủy lượt đó trước khi bắt đầu.',code='CALIBRATION_ALREADY_RUNNING')
    now=datetime.now(timezone.utc)
    repo.close_open_interval(str(sid),now)
    db.add(SessionIntervalModel(id=str(cid),session_id=str(sid),kind='calibration',started_at=now))
    db.commit()

def end(db,sid,cid,now=None):
    row=db.get(SessionIntervalModel,str(cid))
    if not row or row.session_id!=str(sid) or row.kind!='calibration' or row.ended_at is not None:return
    now=now or datetime.now(timezone.utc)
    row.ended_at=max(ensure_utc(row.started_at),now)
    session=db.get(StudySessionModel,str(sid),populate_existing=True)
    if session and session.status=='running':
        db.add(SessionIntervalModel(id=str(uuid4()),session_id=str(sid),kind='paused' if session.calibration_hold else 'active',started_at=row.ended_at))
    db.flush()

def expire(db,session,now):
    current=Repository(db).get_open_interval(session.id)
    if current and current.kind=='calibration':
        deadline=ensure_utc(current.started_at)+timedelta(minutes=5)
        if now>=deadline:end(db,session.id,current.id,deadline)
