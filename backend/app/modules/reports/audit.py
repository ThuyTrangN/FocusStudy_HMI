"""Session-scoped audit transitions; caller controls transaction and ownership."""
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import DateTime, ForeignKey, Index, JSON, String, select
from sqlalchemy.orm import Mapped, mapped_column
from ...core.database import Base

class ReportAuditRow(Base):
    __tablename__='report_audit'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=lambda:str(uuid4()))
    session_id: Mapped[str]=mapped_column(ForeignKey('study_sessions.id',ondelete='CASCADE'),nullable=False)
    kind: Mapped[str]=mapped_column(String(32),nullable=False)
    at: Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)
    until: Mapped[datetime | None]=mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None]=mapped_column(DateTime(timezone=True))
    payload: Mapped[dict]=mapped_column(JSON,nullable=False)
    __table_args__=(Index('ix_report_audit_session_kind_at','session_id','kind','at'),)

def stamp(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

def latest(db,sid,kind):
    return db.scalar(select(ReportAuditRow).where(ReportAuditRow.session_id==str(sid),ReportAuditRow.kind==kind).order_by(ReportAuditRow.at.desc(),ReportAuditRow.id.desc()).limit(1))

def transition(db,sid,kind,payload,at=None,until=None):
    at=at or datetime.now(timezone.utc);old=latest(db,sid,kind)
    if old and old.payload==payload and old.until==until and old.ended_at is None:
        return old
    if old and old.ended_at is None:old.ended_at=max(stamp(old.at),at)
    row=ReportAuditRow(session_id=str(sid),kind=kind,at=at,until=until,payload=payload)
    db.add(row);db.flush();return row

def delay(db,sid,reason,at,until=None,scope='all',prompt_id=None,enabled=True):
    kind='delay_'+reason
    if not enabled:
        old=latest(db,sid,kind)
        if old and old.ended_at is None:old.ended_at=max(stamp(old.at),at)
        return
    return transition(db,sid,kind,{'reason':reason,'scope':scope,'prompt_id':prompt_id},at,until)

def decision(db,sid,outcome,reason,observation_ids,at,prompt_id=None,trigger=None,policy=None):
    return transition(db,sid,'support_decision',{'outcome':outcome,'reason':reason,
        'observation_ids':[str(v) for v in observation_ids or []],
        'prompt_id':str(prompt_id) if prompt_id else None,'trigger':trigger,'policy_version':'2','policy':policy},at)


def close_session(db,sid,at):
    for row in db.scalars(select(ReportAuditRow).where(ReportAuditRow.session_id==str(sid),ReportAuditRow.ended_at.is_(None))):
        row.ended_at=max(stamp(row.at),min(at,stamp(row.until)) if row.until else at)
